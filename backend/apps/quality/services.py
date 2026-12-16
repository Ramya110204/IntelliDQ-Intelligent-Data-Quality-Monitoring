"""Data Quality Assessment Engine combining custom rules and Great Expectations."""

import re
from typing import Any, Dict, List, Optional, Set
import numpy as np
import pandas as pd
from django.db import transaction

from apps.core.json_utils import sanitize_for_json
from apps.datasets.loader import load_version_dataframe
from apps.datasets.models import DatasetVersion
from apps.profiling.services import infer_semantic_type
from apps.quality.ge_validator import NON_NEGATIVE_HINTS, run_great_expectations_validation
from apps.quality.models import QualityAssessment, QualityIssue
from apps.quality.scoring_engine import DataQualityScoringEngine, DimensionMetrics

EMAIL_REGEX = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
DATE_FORMAT_PATTERNS = {
    "iso_dash": re.compile(r"^\d{4}-\d{1,2}-\d{1,2}"),
    "slash_ymd": re.compile(r"^\d{4}/\d{1,2}/\d{1,2}"),
    "slash_dmy_or_mdy": re.compile(r"^\d{1,2}/\d{1,2}/\d{2,4}"),
    "dash_dmy": re.compile(r"^\d{1,2}-\d{1,2}-\d{2,4}"),
    "text_month": re.compile(r"[A-Za-z]{3,}"),
}


def _severity_from_pct(pct: float) -> str:
    if pct >= 25.0:
        return QualityIssue.Severity.CRITICAL
    if pct >= 10.0:
        return QualityIssue.Severity.HIGH
    if pct >= 2.0:
        return QualityIssue.Severity.MEDIUM
    return QualityIssue.Severity.LOW


def _classify_date_pattern(val: str) -> str:
    s = val.strip()
    for name, pat in DATE_FORMAT_PATTERNS.items():
        if pat.search(s):
            return name
    return "other"


def assess_dataframe_quality(
    df: pd.DataFrame,
    weights: Optional[Dict[str, float]] = None,
    custom_rules: Optional[List[dict]] = None,
) -> Dict[str, Any]:
    """Run full data quality assessment and weighted scoring on a DataFrame."""
    row_count = len(df)
    col_count = len(df.columns)
    total_cells = max(row_count * col_count, 1)
    non_null_cells = max(int(df.notna().sum().sum()), 1)

    issues: List[Dict[str, Any]] = []
    invalid_row_indices: Set[int] = set()
    invalid_cells_count = 0
    inconsistent_cells_count = 0
    domain_rule_violation_cells = 0

    # 1. Missing value detection
    missing_cells = int(df.isna().sum().sum())
    for col in df.columns:
        col_name = str(col)
        na_mask = df[col].isna()
        na_count = int(na_mask.sum())
        if na_count > 0:
            pct = round((na_count / max(row_count, 1)) * 100.0, 2)
            sample_idx = df.index[na_mask].tolist()[:10]
            issues.append(
                {
                    "column_name": col_name,
                    "issue_type": QualityIssue.IssueType.MISSING_VALUE,
                    "severity": _severity_from_pct(pct),
                    "affected_rows_count": na_count,
                    "affected_percentage": pct,
                    "sample_row_indices": sample_idx,
                    "sample_values": ["<NULL>"],
                    "rule_name": "completeness_not_null",
                    "description": f"Column '{col_name}' has {na_count} missing values ({pct}%).",
                    "recommended_action": (
                        "Impute missing values (median/mean for numeric, mode/constant for categorical) "
                        "or drop column if >60% missing."
                    ),
                }
            )

    # 2. Duplicate record detection
    dup_mask = df.duplicated(keep="first")
    dup_count = int(dup_mask.sum())
    if dup_count > 0:
        pct = round((dup_count / max(row_count, 1)) * 100.0, 2)
        sample_idx = df.index[dup_mask].tolist()[:10]
        invalid_row_indices.update(df.index[dup_mask].tolist())
        issues.append(
            {
                "column_name": "__dataset__",
                "issue_type": QualityIssue.IssueType.DUPLICATE_RECORD,
                "severity": _severity_from_pct(pct),
                "affected_rows_count": dup_count,
                "affected_percentage": pct,
                "sample_row_indices": sample_idx,
                "sample_values": [],
                "rule_name": "uniqueness_exact_rows",
                "description": f"Detected {dup_count} exact duplicate row(s) ({pct}% of records).",
                "recommended_action": "Remove duplicate rows while retaining the first occurrence.",
            }
        )

    # 3. Per-column Validity, Consistency, and Out-of-Range checks
    for col in df.columns:
        col_name = str(col)
        lower_col = col_name.lower()
        series = df[col]
        non_null = series.dropna()
        if len(non_null) == 0:
            continue

        inferred = infer_semantic_type(series)

        # 3a. Mixed numeric / invalid strings in mostly-numeric column
        if inferred == "numeric_dirty":
            coerced = pd.to_numeric(non_null, errors="coerce")
            bad_mask = coerced.isna()
            bad_count = int(bad_mask.sum())
            if bad_count > 0:
                invalid_cells_count += bad_count
                domain_rule_violation_cells += bad_count
                bad_indices = non_null.index[bad_mask].tolist()
                invalid_row_indices.update(bad_indices)
                pct = round((bad_count / max(row_count, 1)) * 100.0, 2)
                issues.append(
                    {
                        "column_name": col_name,
                        "issue_type": QualityIssue.IssueType.INVALID_VALUE,
                        "severity": _severity_from_pct(pct),
                        "affected_rows_count": bad_count,
                        "affected_percentage": pct,
                        "sample_row_indices": bad_indices[:10],
                        "sample_values": non_null[bad_mask].astype(str).head(5).tolist(),
                        "rule_name": "type_conformance_numeric",
                        "description": (
                            f"Column '{col_name}' is predominantly numeric but contains "
                            f"{bad_count} non-numeric invalid value(s)."
                        ),
                        "recommended_action": "Coerce to numeric and handle or impute unparseable tokens.",
                    }
                )

        # 3b. Email format validity
        if "email" in lower_col:
            str_vals = non_null.astype(str).str.strip()
            bad_email_mask = ~str_vals.str.match(EMAIL_REGEX)
            bad_count = int(bad_email_mask.sum())
            if bad_count > 0:
                invalid_cells_count += bad_count
                domain_rule_violation_cells += bad_count
                bad_indices = str_vals.index[bad_email_mask].tolist()
                invalid_row_indices.update(bad_indices)
                pct = round((bad_count / max(row_count, 1)) * 100.0, 2)
                issues.append(
                    {
                        "column_name": col_name,
                        "issue_type": QualityIssue.IssueType.INVALID_VALUE,
                        "severity": _severity_from_pct(pct),
                        "affected_rows_count": bad_count,
                        "affected_percentage": pct,
                        "sample_row_indices": bad_indices[:10],
                        "sample_values": str_vals[bad_email_mask].head(5).tolist(),
                        "rule_name": "regex_email_format",
                        "description": f"Column '{col_name}' contains {bad_count} malformed email address(es).",
                        "recommended_action": "Flag or replace malformed email entries for manual review.",
                    }
                )

        # 3c. Datetime validity & format consistency
        if inferred == "datetime" or any(tok in lower_col for tok in ("date", "timestamp", "dob")):
            if not pd.api.types.is_datetime64_any_dtype(series):
                str_vals = non_null.astype(str).str.strip()
                parsed = pd.to_datetime(str_vals, errors="coerce", format="mixed")
                bad_dt_mask = parsed.isna()
                bad_dt_count = int(bad_dt_mask.sum())
                if bad_dt_count > 0 and bad_dt_count < len(str_vals):
                    invalid_cells_count += bad_dt_count
                    bad_indices = str_vals.index[bad_dt_mask].tolist()
                    invalid_row_indices.update(bad_indices)
                    pct = round((bad_dt_count / max(row_count, 1)) * 100.0, 2)
                    issues.append(
                        {
                            "column_name": col_name,
                            "issue_type": QualityIssue.IssueType.INVALID_VALUE,
                            "severity": _severity_from_pct(pct),
                            "affected_rows_count": bad_dt_count,
                            "affected_percentage": pct,
                            "sample_row_indices": bad_indices[:10],
                            "sample_values": str_vals[bad_dt_mask].head(5).tolist(),
                            "rule_name": "datetime_parseability",
                            "description": f"Column '{col_name}' has {bad_dt_count} unparseable date string(s).",
                            "recommended_action": "Standardize valid dates to ISO-8601 (YYYY-MM-DD) and handle invalid dates.",
                        }
                    )

                valid_strs = str_vals[~bad_dt_mask]
                if len(valid_strs) > 1:
                    patterns = valid_strs.apply(_classify_date_pattern)
                    pattern_counts = patterns.value_counts()
                    if len(pattern_counts) > 1:
                        dominant_pattern = pattern_counts.index[0]
                        minor_mask = patterns != dominant_pattern
                        minor_count = int(minor_mask.sum())
                        inconsistent_cells_count += minor_count
                        pct = round((minor_count / max(row_count, 1)) * 100.0, 2)
                        issues.append(
                            {
                                "column_name": col_name,
                                "issue_type": QualityIssue.IssueType.INCONSISTENT_FORMAT,
                                "severity": _severity_from_pct(pct),
                                "affected_rows_count": minor_count,
                                "affected_percentage": pct,
                                "sample_row_indices": valid_strs.index[minor_mask].tolist()[:10],
                                "sample_values": valid_strs[minor_mask].head(5).tolist(),
                                "rule_name": "consistent_date_format",
                                "description": (
                                    f"Column '{col_name}' mixes {len(pattern_counts)} date formats "
                                    f"(dominant: {dominant_pattern})."
                                ),
                                "recommended_action": "Standardize all date values to ISO-8601 format (YYYY-MM-DD).",
                            }
                        )

        # 3d. Categorical casing/whitespace inconsistency
        if inferred == "categorical":
            str_vals = non_null.astype(str)
            normalized = str_vals.str.strip().str.lower()
            # Map normalized form -> distinct raw variants
            variants_by_norm: Dict[str, Set[str]] = {}
            for raw_v, norm_v in zip(str_vals, normalized):
                variants_by_norm.setdefault(norm_v, set()).add(raw_v)

            inconsistent_norms = {k for k, v in variants_by_norm.items() if len(v) > 1}
            if inconsistent_norms:
                # Count rows whose raw value differs from the most frequent variant of its normalized group
                inc_indices = []
                sample_bad = []
                for norm_key in inconsistent_norms:
                    group_mask = normalized == norm_key
                    group_raw = str_vals[group_mask]
                    canonical = group_raw.mode().iloc[0]
                    diff_mask = group_raw != canonical
                    inc_indices.extend(group_raw.index[diff_mask].tolist())
                    sample_bad.extend(list(variants_by_norm[norm_key])[:3])

                inc_count = len(inc_indices)
                if inc_count > 0:
                    inconsistent_cells_count += inc_count
                    pct = round((inc_count / max(row_count, 1)) * 100.0, 2)
                    issues.append(
                        {
                            "column_name": col_name,
                            "issue_type": QualityIssue.IssueType.INCONSISTENT_FORMAT,
                            "severity": _severity_from_pct(pct),
                            "affected_rows_count": inc_count,
                            "affected_percentage": pct,
                            "sample_row_indices": inc_indices[:10],
                            "sample_values": sample_bad[:6],
                            "rule_name": "categorical_casing_whitespace",
                            "description": (
                                f"Column '{col_name}' has {len(inconsistent_norms)} category group(s) "
                                f"with inconsistent casing or whitespace ({inc_count} rows)."
                            ),
                            "recommended_action": "Trim whitespace and normalize category casing consistently.",
                        }
                    )

        # 3e. Domain Out-of-Range checks for numeric columns
        if inferred in {"numeric", "numeric_dirty"}:
            num_vals = pd.to_numeric(series, errors="coerce").dropna()
            if len(num_vals) > 0:
                oor_mask = pd.Series(False, index=num_vals.index)
                rule_desc = []

                if any(hint in lower_col for hint in NON_NEGATIVE_HINTS):
                    neg_mask = num_vals < 0
                    if neg_mask.any():
                        oor_mask = oor_mask | neg_mask
                        rule_desc.append("negative value in non-negative domain column")

                if "age" in lower_col:
                    age_mask = (num_vals < 0) | (num_vals > 120)
                    if age_mask.any():
                        oor_mask = oor_mask | age_mask
                        rule_desc.append("age outside [0, 120]")

                if any(tok in lower_col for tok in ("percent", "pct", "percentage")):
                    pct_mask = (num_vals < 0) | (num_vals > 100)
                    if pct_mask.any():
                        oor_mask = oor_mask | pct_mask
                        rule_desc.append("percentage outside [0, 100]")

                # Extreme IQR fence (3 * IQR) for general out-of-range detection
                q1 = float(num_vals.quantile(0.25))
                q3 = float(num_vals.quantile(0.75))
                iqr = q3 - q1
                if iqr > 0 and not oor_mask.any():
                    extreme_mask = (num_vals < (q1 - 3.0 * iqr)) | (num_vals > (q3 + 3.0 * iqr))
                    if extreme_mask.any():
                        oor_mask = oor_mask | extreme_mask
                        rule_desc.append(
                            f"extreme statistical range outside [{q1 - 3*iqr:.2f}, {q3 + 3*iqr:.2f}]"
                        )

                oor_count = int(oor_mask.sum())
                if oor_count > 0:
                    invalid_cells_count += oor_count
                    domain_rule_violation_cells += oor_count
                    oor_idx = num_vals.index[oor_mask].tolist()
                    invalid_row_indices.update(oor_idx)
                    pct = round((oor_count / max(row_count, 1)) * 100.0, 2)
                    issues.append(
                        {
                            "column_name": col_name,
                            "issue_type": QualityIssue.IssueType.OUT_OF_RANGE,
                            "severity": _severity_from_pct(pct),
                            "affected_rows_count": oor_count,
                            "affected_percentage": pct,
                            "sample_row_indices": oor_idx[:10],
                            "sample_values": num_vals[oor_mask].head(5).tolist(),
                            "rule_name": "domain_and_statistical_range",
                            "description": (
                                f"Column '{col_name}' has {oor_count} out-of-range value(s): "
                                + "; ".join(rule_desc)
                            ),
                            "recommended_action": "Review out-of-range values; cap, replace, or flag as invalid.",
                        }
                    )

    # 4. Great Expectations validation suite
    ge_summary = run_great_expectations_validation(df, custom_rules=custom_rules)
    for exp in ge_summary.get("expectations", []):
        if not exp.get("success", True):
            unexp_cnt = int(exp.get("unexpected_count", 0) or 0)
            col_name = exp.get("column", "__dataset__")
            pct = round((unexp_cnt / max(row_count, 1)) * 100.0, 2) if row_count else 0.0
            issues.append(
                {
                    "column_name": col_name,
                    "issue_type": QualityIssue.IssueType.VALIDATION_ERROR,
                    "severity": _severity_from_pct(pct),
                    "affected_rows_count": unexp_cnt,
                    "affected_percentage": pct,
                    "sample_row_indices": [],
                    "sample_values": [],
                    "rule_name": f"ge:{exp.get('expectation_type', 'expectation')}",
                    "description": (
                        f"Great Expectations rule '{exp.get('expectation_type')}' failed on "
                        f"column '{col_name}' ({unexp_cnt} unexpected values)."
                    ),
                    "recommended_action": "Inspect failing records against schema expectations.",
                }
            )

    # 5. Compute dimensional scores
    completeness = 100.0 * (1.0 - (missing_cells / total_cells))
    uniqueness = 100.0 * (1.0 - (dup_count / max(row_count, 1)))
    validity = 100.0 * (1.0 - min(1.0, invalid_cells_count / non_null_cells))
    consistency = 100.0 * (1.0 - min(1.0, inconsistent_cells_count / non_null_cells))

    ge_pass_rate = float(ge_summary.get("pass_rate_pct", 100.0))
    domain_plausibility_rate = 100.0 * (1.0 - min(1.0, domain_rule_violation_cells / non_null_cells))
    accuracy_validation = 0.6 * ge_pass_rate + 0.4 * domain_plausibility_rate

    engine = DataQualityScoringEngine(weights=weights)
    score_bundle = engine.calculate(
        DimensionMetrics(
            completeness=completeness,
            uniqueness=uniqueness,
            validity=validity,
            consistency=consistency,
            accuracy_validation=accuracy_validation,
        )
    )

    return sanitize_for_json(
        {
            **score_bundle,
            "ge_validation_summary": ge_summary,
            "custom_rules_applied": custom_rules or [],
            "total_issues_count": len(issues),
            "invalid_records_count": len(invalid_row_indices),
            "issues": issues,
        }
    )


def run_quality_assessment_for_version(
    version: DatasetVersion,
    user=None,
    weights: Optional[Dict[str, float]] = None,
    custom_rules: Optional[List[dict]] = None,
) -> QualityAssessment:
    """Assess quality for a DatasetVersion and persist QualityAssessment + QualityIssues."""
    df = load_version_dataframe(version)
    effective_weights = weights or (
        getattr(user, "default_dq_weights", None) if user and getattr(user, "is_authenticated", False) else None
    )
    assessed = assess_dataframe_quality(
        df,
        weights=effective_weights,
        custom_rules=custom_rules,
    )

    with transaction.atomic():
        assessment = QualityAssessment.objects.create(
            dataset_version=version,
            completeness_score=assessed["completeness_score"],
            uniqueness_score=assessed["uniqueness_score"],
            validity_score=assessed["validity_score"],
            consistency_score=assessed["consistency_score"],
            accuracy_validation_score=assessed["accuracy_validation_score"],
            overall_dq_score=assessed["overall_dq_score"],
            weights_used=assessed["weights_used"],
            ge_validation_summary=assessed["ge_validation_summary"],
            custom_rules_applied=assessed["custom_rules_applied"],
            total_issues_count=assessed["total_issues_count"],
            invalid_records_count=assessed["invalid_records_count"],
            scoring_methodology_notes=assessed["methodology_notes"],
            created_by=user if user and getattr(user, "is_authenticated", False) else None,
        )
        issue_objs = [
            QualityIssue(assessment=assessment, **issue_data)
            for issue_data in assessed["issues"]
        ]
        if issue_objs:
            QualityIssue.objects.bulk_create(issue_objs)

    return assessment
