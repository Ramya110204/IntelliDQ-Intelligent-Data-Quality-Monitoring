"""Intelligent Data Cleaning engine: recommendations, preview diffs, and safe versioned execution."""

import hashlib
import warnings
from typing import Any, Dict, List, Tuple
import numpy as np
import pandas as pd
from django.core.files.base import ContentFile
from django.db import transaction
from django.utils import timezone

from apps.cleaning.models import CleaningOperation
from apps.core.exceptions import DatasetProcessingError
from apps.core.json_utils import sanitize_for_json
from apps.datasets.loader import (
    dataframe_to_bytes,
    extract_columns_metadata,
    load_version_dataframe,
)
from apps.datasets.models import Dataset, DatasetVersion
from apps.profiling.services import infer_semantic_type, run_profiling_for_version
from apps.quality.ge_validator import NON_NEGATIVE_HINTS
from apps.quality.services import assess_dataframe_quality, run_quality_assessment_for_version


def apply_single_operation_to_df(
    df: pd.DataFrame,
    operation_type: str,
    column_name: str,
    parameters: Dict[str, Any],
) -> Tuple[pd.DataFrame, int, Dict[str, Any]]:
    """
    Apply a single cleaning transformation to a copy of df.
    Returns (cleaned_df, affected_rows_count, preview_diff_dict).
    """
    out = df.copy()
    before_rows = len(out)
    col = column_name
    sample_changes: List[Dict[str, Any]] = []

    if operation_type == CleaningOperation.OperationType.DUPLICATE_REMOVAL:
        keep = parameters.get("keep", "first")
        if keep not in {"first", "last"}:
            keep = "first"
        dup_mask = out.duplicated(keep=keep)
        affected = int(dup_mask.sum())
        out = out.drop_duplicates(keep=keep).reset_index(drop=True)
        return out, affected, sanitize_for_json(
            {
                "rows_before": before_rows,
                "rows_after": len(out),
                "rows_removed": affected,
                "sample_changes": [
                    {"row_index": int(idx), "before": "Duplicate row", "after": "Removed"}
                    for idx in df.index[dup_mask][:8]
                ],
            }
        )

    if col not in out.columns:
        raise DatasetProcessingError(f"Column '{col}' does not exist in dataset.")

    original_col = out[col].copy()

    if operation_type == CleaningOperation.OperationType.MISSING_IMPUTATION:
        strategy = parameters.get("strategy", "median")
        na_mask = out[col].isna()
        affected = int(na_mask.sum())
        if affected == 0:
            return out, 0, {"rows_before": before_rows, "rows_after": before_rows, "sample_changes": []}

        if strategy == "drop_rows":
            out = out.dropna(subset=[col]).reset_index(drop=True)
            return out, affected, sanitize_for_json(
                {
                    "rows_before": before_rows,
                    "rows_after": len(out),
                    "rows_removed": affected,
                    "sample_changes": [
                        {"row_index": int(idx), "before": None, "after": "Row dropped"}
                        for idx in df.index[na_mask][:8]
                    ],
                }
            )
        elif strategy in {"mean", "median"}:
            num_s = pd.to_numeric(out[col], errors="coerce")
            fill_val = float(num_s.mean()) if strategy == "mean" else float(num_s.median())
            if pd.isna(fill_val):
                fill_val = 0.0
            fill_val = round(fill_val, 4)
            out[col] = out[col].fillna(fill_val)
        elif strategy == "mode":
            modes = out[col].dropna().mode()
            fill_val = modes.iloc[0] if len(modes) > 0 else "Unknown"
            out[col] = out[col].fillna(fill_val)
        elif strategy == "ffill":
            out[col] = out[col].ffill().bfill()
        elif strategy == "bfill":
            out[col] = out[col].bfill().ffill()
        elif strategy == "constant":
            fill_val = parameters.get("fill_value", "Unknown")
            out[col] = out[col].fillna(fill_val)
        else:
            raise DatasetProcessingError(f"Unsupported imputation strategy '{strategy}'.")

        for idx in df.index[na_mask][:8]:
            sample_changes.append(
                {"row_index": int(idx), "before": original_col.loc[idx], "after": out[col].loc[idx]}
            )

    elif operation_type == CleaningOperation.OperationType.DTYPE_CORRECTION:
        target_type = parameters.get("target_type", "numeric")
        if target_type == "numeric":
            coerced = pd.to_numeric(out[col], errors="coerce")
            changed_mask = (original_col.astype(str) != coerced.astype(str)) & original_col.notna()
            if parameters.get("impute_coerced_nulls", True) and coerced.isna().any():
                med = coerced.median()
                if not pd.isna(med):
                    coerced = coerced.fillna(round(float(med), 4))
            out[col] = coerced
        elif target_type == "datetime":
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                parsed = pd.to_datetime(out[col], errors="coerce", format="mixed")
            out[col] = parsed.dt.strftime("%Y-%m-%d").where(parsed.notna(), np.nan)
            changed_mask = original_col.astype(str) != out[col].astype(str)
        elif target_type == "boolean":
            true_set = {"true", "yes", "y", "1", "1.0"}
            false_set = {"false", "no", "n", "0", "0.0"}

            def _map_bool(v):
                if pd.isna(v):
                    return np.nan
                s = str(v).strip().lower()
                if s in true_set:
                    return True
                if s in false_set:
                    return False
                return np.nan

            out[col] = out[col].apply(_map_bool)
            changed_mask = original_col.astype(str) != out[col].astype(str)
        else:
            out[col] = out[col].astype(str).str.strip()
            changed_mask = original_col.astype(str) != out[col].astype(str)

        affected = int(changed_mask.sum())
        for idx in df.index[changed_mask][:8]:
            sample_changes.append(
                {"row_index": int(idx), "before": original_col.loc[idx], "after": out[col].loc[idx]}
            )

    elif operation_type == CleaningOperation.OperationType.DATE_STANDARDIZATION:
        date_fmt = parameters.get("date_format", "%Y-%m-%d")
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            parsed = pd.to_datetime(out[col], errors="coerce", format="mixed")
        formatted = parsed.dt.strftime(date_fmt)
        out[col] = formatted.where(parsed.notna(), np.nan)
        changed_mask = (original_col.fillna("<NA>").astype(str) != out[col].fillna("<NA>").astype(str))
        affected = int(changed_mask.sum())
        for idx in df.index[changed_mask][:8]:
            sample_changes.append(
                {"row_index": int(idx), "before": original_col.loc[idx], "after": out[col].loc[idx]}
            )

    elif operation_type == CleaningOperation.OperationType.CATEGORICAL_STANDARDIZATION:
        mode = parameters.get("mode", "canonical_mode")
        mapping = parameters.get("mapping", {})
        non_null_mask = out[col].notna()
        cleaned_series = out[col].copy()

        if mapping and isinstance(mapping, dict):
            cleaned_series.loc[non_null_mask] = (
                cleaned_series.loc[non_null_mask].astype(str).str.strip().replace(mapping)
            )
        elif mode == "trim_and_lower":
            cleaned_series.loc[non_null_mask] = (
                cleaned_series.loc[non_null_mask].astype(str).str.strip().str.lower()
            )
        elif mode == "trim_and_upper":
            cleaned_series.loc[non_null_mask] = (
                cleaned_series.loc[non_null_mask].astype(str).str.strip().str.upper()
            )
        elif mode == "trim_and_title":
            cleaned_series.loc[non_null_mask] = (
                cleaned_series.loc[non_null_mask].astype(str).str.strip().str.title()
            )
        else:
            # Map each case/whitespace group to its most frequent raw label (or Title Case if tied)
            raw_vals = cleaned_series.loc[non_null_mask].astype(str)
            norm_vals = raw_vals.str.strip().str.lower()
            canon_map: Dict[str, str] = {}
            for norm_k in norm_vals.unique():
                group = raw_vals[norm_vals == norm_k]
                top_raw = group.str.strip().mode().iloc[0]
                canon_map[norm_k] = top_raw
            cleaned_series.loc[non_null_mask] = norm_vals.map(canon_map)

        out[col] = cleaned_series
        changed_mask = original_col.fillna("<NA>").astype(str) != out[col].fillna("<NA>").astype(str)
        affected = int(changed_mask.sum())
        for idx in df.index[changed_mask][:8]:
            sample_changes.append(
                {"row_index": int(idx), "before": original_col.loc[idx], "after": out[col].loc[idx]}
            )

    elif operation_type == CleaningOperation.OperationType.INVALID_VALUE_HANDLING:
        action = parameters.get("action", "coerce_and_impute")
        lower_col = col.lower()
        num_s = pd.to_numeric(out[col], errors="coerce")
        if action == "clamp_non_negative" or any(h in lower_col for h in NON_NEGATIVE_HINTS):
            # Replace non-numeric or negative values
            invalid_mask = out[col].notna() & (num_s.isna() | (num_s < 0))
            if "age" in lower_col:
                invalid_mask = invalid_mask | (num_s > 120)
            valid_vals = num_s[~invalid_mask & num_s.notna()]
            replacement = float(valid_vals.median()) if len(valid_vals) > 0 else 0.0
            if action == "set_null":
                out.loc[invalid_mask, col] = np.nan
            else:
                out[col] = num_s
                out.loc[invalid_mask, col] = round(replacement, 4)
        else:
            # Generic coerce invalid numeric tokens to median or NaN
            invalid_mask = out[col].notna() & num_s.isna()
            valid_vals = num_s.dropna()
            if action == "set_null" or len(valid_vals) == 0:
                out.loc[invalid_mask, col] = np.nan
            else:
                out[col] = num_s.fillna(round(float(valid_vals.median()), 4))

        changed_mask = original_col.fillna("<NA>").astype(str) != out[col].fillna("<NA>").astype(str)
        affected = int(changed_mask.sum())
        for idx in df.index[changed_mask][:8]:
            sample_changes.append(
                {"row_index": int(idx), "before": original_col.loc[idx], "after": out[col].loc[idx]}
            )

    elif operation_type == CleaningOperation.OperationType.OUTLIER_TREATMENT:
        method = parameters.get("method", "winsorize_iqr")
        num_s = pd.to_numeric(out[col], errors="coerce")
        non_null_num = num_s.dropna()
        if len(non_null_num) < 4:
            return out, 0, {"rows_before": before_rows, "rows_after": before_rows, "sample_changes": []}
        q1 = float(non_null_num.quantile(0.25))
        q3 = float(non_null_num.quantile(0.75))
        iqr = q3 - q1
        lower_fence = q1 - 1.5 * iqr
        upper_fence = q3 + 1.5 * iqr
        outlier_mask = (num_s < lower_fence) | (num_s > upper_fence)

        if method == "flag_column":
            flag_col = f"{col}_is_outlier"
            out[flag_col] = outlier_mask.fillna(False)
            affected = int(outlier_mask.sum())
            for idx in df.index[outlier_mask][:8]:
                sample_changes.append(
                    {"row_index": int(idx), "before": original_col.loc[idx], "after": f"Flagged in {flag_col}"}
                )
            return out, affected, sanitize_for_json(
                {
                    "rows_before": before_rows,
                    "rows_after": len(out),
                    "flag_column_added": flag_col,
                    "sample_changes": sample_changes,
                }
            )
        elif method == "median_replace":
            med = round(float(non_null_num.median()), 4)
            out.loc[outlier_mask, col] = med
        else:
            # Default: winsorize / cap to IQR fences
            out[col] = num_s.clip(lower=round(lower_fence, 4), upper=round(upper_fence, 4))

        changed_mask = outlier_mask.fillna(False)
        affected = int(changed_mask.sum())
        for idx in df.index[changed_mask][:8]:
            sample_changes.append(
                {"row_index": int(idx), "before": original_col.loc[idx], "after": out[col].loc[idx]}
            )
    else:
        raise DatasetProcessingError(f"Unsupported operation_type '{operation_type}'.")

    return out, affected, sanitize_for_json(
        {
            "rows_before": before_rows,
            "rows_after": len(out),
            "sample_changes": sample_changes,
        }
    )


def generate_cleaning_recommendations(version: DatasetVersion, user=None) -> List[CleaningOperation]:
    """Inspect a DatasetVersion and persist intelligent CleaningOperation recommendations."""
    df = load_version_dataframe(version)
    created_ops: List[CleaningOperation] = []

    # Clear un-applied old 'recommended' suggestions for this version to avoid stale duplicates
    CleaningOperation.objects.filter(
        source_version=version,
        status=CleaningOperation.Status.RECOMMENDED,
    ).delete()

    # 1. Duplicate removal recommendation
    dup_count = int(df.duplicated().sum())
    if dup_count > 0:
        _, _, diff = apply_single_operation_to_df(
            df, CleaningOperation.OperationType.DUPLICATE_REMOVAL, "__dataset__", {"keep": "first"}
        )
        created_ops.append(
            CleaningOperation.objects.create(
                dataset=version.dataset,
                source_version=version,
                operation_type=CleaningOperation.OperationType.DUPLICATE_REMOVAL,
                column_name="__dataset__",
                parameters={"keep": "first"},
                recommendation_reason=f"Detected {dup_count} exact duplicate record(s) lowering Uniqueness score.",
                estimated_rows_affected=dup_count,
                preview_diff=diff,
                status=CleaningOperation.Status.RECOMMENDED,
                created_by=user,
            )
        )

    for col in df.columns:
        col_name = str(col)
        lower_col = col_name.lower()
        series = df[col]
        inferred = infer_semantic_type(series)

        # 2. Dirty numeric -> Data type correction / invalid value handling
        if inferred == "numeric_dirty":
            coerced = pd.to_numeric(series, errors="coerce")
            bad_cnt = int((series.notna() & coerced.isna()).sum())
            if bad_cnt > 0:
                _, est, diff = apply_single_operation_to_df(
                    df,
                    CleaningOperation.OperationType.DTYPE_CORRECTION,
                    col_name,
                    {"target_type": "numeric", "impute_coerced_nulls": True},
                )
                created_ops.append(
                    CleaningOperation.objects.create(
                        dataset=version.dataset,
                        source_version=version,
                        operation_type=CleaningOperation.OperationType.DTYPE_CORRECTION,
                        column_name=col_name,
                        parameters={"target_type": "numeric", "impute_coerced_nulls": True},
                        recommendation_reason=(
                            f"Column '{col_name}' contains {bad_cnt} non-numeric string token(s) in a numeric field."
                        ),
                        estimated_rows_affected=est,
                        preview_diff=diff,
                        status=CleaningOperation.Status.RECOMMENDED,
                        created_by=user,
                    )
                )

        # 3. Negative / out-of-range domain values
        if inferred in {"numeric", "numeric_dirty"} and any(h in lower_col for h in NON_NEGATIVE_HINTS):
            num_s = pd.to_numeric(series, errors="coerce")
            bad_domain = (num_s < 0) | ((num_s > 120) if "age" in lower_col else False)
            bad_cnt = int(bad_domain.sum())
            if bad_cnt > 0:
                _, est, diff = apply_single_operation_to_df(
                    df,
                    CleaningOperation.OperationType.INVALID_VALUE_HANDLING,
                    col_name,
                    {"action": "clamp_non_negative"},
                )
                created_ops.append(
                    CleaningOperation.objects.create(
                        dataset=version.dataset,
                        source_version=version,
                        operation_type=CleaningOperation.OperationType.INVALID_VALUE_HANDLING,
                        column_name=col_name,
                        parameters={"action": "clamp_non_negative"},
                        recommendation_reason=(
                            f"Column '{col_name}' has {bad_cnt} domain-invalid value(s) (e.g., negative values)."
                        ),
                        estimated_rows_affected=est,
                        preview_diff=diff,
                        status=CleaningOperation.Status.RECOMMENDED,
                        created_by=user,
                    )
                )

        # 4. Date format standardization
        if inferred == "datetime" or any(tok in lower_col for tok in ("date", "timestamp", "dob")):
            if not pd.api.types.is_datetime64_any_dtype(series):
                _, est, diff = apply_single_operation_to_df(
                    df,
                    CleaningOperation.OperationType.DATE_STANDARDIZATION,
                    col_name,
                    {"date_format": "%Y-%m-%d"},
                )
                if est > 0:
                    created_ops.append(
                        CleaningOperation.objects.create(
                            dataset=version.dataset,
                            source_version=version,
                            operation_type=CleaningOperation.OperationType.DATE_STANDARDIZATION,
                            column_name=col_name,
                            parameters={"date_format": "%Y-%m-%d"},
                            recommendation_reason=(
                                f"Column '{col_name}' has {est} value(s) not standardized to ISO-8601 (YYYY-MM-DD)."
                            ),
                            estimated_rows_affected=est,
                            preview_diff=diff,
                            status=CleaningOperation.Status.RECOMMENDED,
                            created_by=user,
                        )
                    )

        # 5. Categorical value standardization
        if inferred == "categorical":
            non_null = series.dropna().astype(str)
            if len(non_null) > 0:
                norm = non_null.str.strip().str.lower()
                has_variants = any(non_null[norm == k].nunique() > 1 for k in norm.unique())
                has_whitespace = bool((non_null != non_null.str.strip()).any())
                if has_variants or has_whitespace:
                    _, est, diff = apply_single_operation_to_df(
                        df,
                        CleaningOperation.OperationType.CATEGORICAL_STANDARDIZATION,
                        col_name,
                        {"mode": "canonical_mode"},
                    )
                    if est > 0:
                        created_ops.append(
                            CleaningOperation.objects.create(
                                dataset=version.dataset,
                                source_version=version,
                                operation_type=CleaningOperation.OperationType.CATEGORICAL_STANDARDIZATION,
                                column_name=col_name,
                                parameters={"mode": "canonical_mode"},
                                recommendation_reason=(
                                    f"Column '{col_name}' has inconsistent casing or extra whitespace across {est} row(s)."
                                ),
                                estimated_rows_affected=est,
                                preview_diff=diff,
                                status=CleaningOperation.Status.RECOMMENDED,
                                created_by=user,
                            )
                        )

        # 6. Missing value imputation
        na_cnt = int(series.isna().sum())
        if na_cnt > 0:
            strategy = "median" if inferred in {"numeric", "numeric_dirty"} else "mode"
            _, est, diff = apply_single_operation_to_df(
                df,
                CleaningOperation.OperationType.MISSING_IMPUTATION,
                col_name,
                {"strategy": strategy},
            )
            created_ops.append(
                CleaningOperation.objects.create(
                    dataset=version.dataset,
                    source_version=version,
                    operation_type=CleaningOperation.OperationType.MISSING_IMPUTATION,
                    column_name=col_name,
                    parameters={"strategy": strategy},
                    recommendation_reason=(
                        f"Column '{col_name}' has {na_cnt} missing value(s); {strategy} imputation recommended."
                    ),
                    estimated_rows_affected=est,
                    preview_diff=diff,
                    status=CleaningOperation.Status.RECOMMENDED,
                    created_by=user,
                )
            )

        # 7. Outlier treatment recommendation (optional, advisory)
        if inferred == "numeric":
            num_s = pd.to_numeric(series, errors="coerce").dropna()
            if len(num_s) >= 8:
                q1, q3 = float(num_s.quantile(0.25)), float(num_s.quantile(0.75))
                iqr = q3 - q1
                if iqr > 0:
                    out_cnt = int(((num_s < q1 - 1.5 * iqr) | (num_s > q3 + 1.5 * iqr)).sum())
                    if out_cnt > 0:
                        _, est, diff = apply_single_operation_to_df(
                            df,
                            CleaningOperation.OperationType.OUTLIER_TREATMENT,
                            col_name,
                            {"method": "winsorize_iqr"},
                        )
                        created_ops.append(
                            CleaningOperation.objects.create(
                                dataset=version.dataset,
                                source_version=version,
                                operation_type=CleaningOperation.OperationType.OUTLIER_TREATMENT,
                                column_name=col_name,
                                parameters={"method": "winsorize_iqr"},
                                recommendation_reason=(
                                    f"Column '{col_name}' has {out_cnt} statistical outlier(s) outside IQR fences. "
                                    "Approve only if extreme values are confirmed errors."
                                ),
                                estimated_rows_affected=est,
                                preview_diff=diff,
                                status=CleaningOperation.Status.RECOMMENDED,
                                created_by=user,
                            )
                        )

    return created_ops


def preview_cleaning_operations(
    version: DatasetVersion,
    operations: List[Dict[str, Any]],
    user=None,
) -> Dict[str, Any]:
    """Simulate a sequence of cleaning operations and compute before/after preview + projected DQ score."""
    df_before = load_version_dataframe(version)
    df_after = df_before.copy()
    op_summaries = []

    for op in operations:
        op_type = op["operation_type"]
        col_name = op.get("column_name", "__dataset__")
        params = op.get("parameters", {})
        df_after, affected, diff = apply_single_operation_to_df(df_after, op_type, col_name, params)
        op_summaries.append(
            {
                "operation_type": op_type,
                "column_name": col_name,
                "parameters": params,
                "affected_rows": affected,
                "diff": diff,
            }
        )

    weights = getattr(user, "default_dq_weights", None) if user else None
    before_quality = assess_dataframe_quality(df_before, weights=weights)
    after_quality = assess_dataframe_quality(df_after, weights=weights)

    return sanitize_for_json(
        {
            "rows_before": len(df_before),
            "rows_after": len(df_after),
            "columns_before": len(df_before.columns),
            "columns_after": len(df_after.columns),
            "score_before": before_quality["overall_dq_score"],
            "projected_score_after": after_quality["overall_dq_score"],
            "score_improvement": round(
                after_quality["overall_dq_score"] - before_quality["overall_dq_score"], 2
            ),
            "dimension_comparison": {
                "completeness": [before_quality["completeness_score"], after_quality["completeness_score"]],
                "uniqueness": [before_quality["uniqueness_score"], after_quality["uniqueness_score"]],
                "validity": [before_quality["validity_score"], after_quality["validity_score"]],
                "consistency": [before_quality["consistency_score"], after_quality["consistency_score"]],
                "accuracy": [
                    before_quality["accuracy_validation_score"],
                    after_quality["accuracy_validation_score"],
                ],
            },
            "operation_summaries": op_summaries,
            "sample_rows_after": df_after.head(15).to_dict(orient="records"),
        }
    )


def apply_approved_cleaning_operations(
    version: DatasetVersion,
    operation_ids: List[str] | None = None,
    custom_operations: List[Dict[str, Any]] | None = None,
    user=None,
) -> Dict[str, Any]:
    """
    Execute approved (or explicitly selected) cleaning operations on a copy of the dataset
    and persist a brand-new cleaned DatasetVersion without touching the original file.
    """
    df = load_version_dataframe(version)
    ops_to_apply: List[CleaningOperation] = []

    if operation_ids:
        ops_to_apply = list(
            CleaningOperation.objects.filter(
                id__in=operation_ids,
                source_version=version,
            ).exclude(status=CleaningOperation.Status.REJECTED)
        )
    elif not custom_operations:
        ops_to_apply = list(
            CleaningOperation.objects.filter(
                source_version=version,
                status=CleaningOperation.Status.APPROVED,
            )
        )

    if not ops_to_apply and not custom_operations:
        raise DatasetProcessingError("No approved or custom cleaning operations selected to apply.")

    # Order operations deterministically: dtype/invalid -> dates/categorical -> missing -> duplicates -> outliers
    priority = {
        CleaningOperation.OperationType.DTYPE_CORRECTION: 1,
        CleaningOperation.OperationType.INVALID_VALUE_HANDLING: 2,
        CleaningOperation.OperationType.DATE_STANDARDIZATION: 3,
        CleaningOperation.OperationType.CATEGORICAL_STANDARDIZATION: 4,
        CleaningOperation.OperationType.MISSING_IMPUTATION: 5,
        CleaningOperation.OperationType.DUPLICATE_REMOVAL: 6,
        CleaningOperation.OperationType.OUTLIER_TREATMENT: 7,
    }
    ops_to_apply.sort(key=lambda o: priority.get(o.operation_type, 99))

    applied_records = []
    for op in ops_to_apply:
        df, affected, diff = apply_single_operation_to_df(
            df, op.operation_type, op.column_name, op.parameters
        )
        applied_records.append((op, affected, diff))

    created_custom_ops: List[Tuple[CleaningOperation, int, Dict[str, Any]]] = []
    for cop in custom_operations or []:
        op_type = cop["operation_type"]
        col_name = cop.get("column_name", "__dataset__")
        params = cop.get("parameters", {})
        df, affected, diff = apply_single_operation_to_df(df, op_type, col_name, params)
        op_obj = CleaningOperation(
            dataset=version.dataset,
            source_version=version,
            operation_type=op_type,
            column_name=col_name,
            parameters=params,
            recommendation_reason=cop.get("reason", "User-configured cleaning operation"),
            estimated_rows_affected=affected,
            status=CleaningOperation.Status.APPROVED,
            created_by=user,
            approved_by=user,
        )
        created_custom_ops.append((op_obj, affected, diff))

    fmt = version.dataset.file_format
    raw_bytes = dataframe_to_bytes(df, fmt)
    file_hash = hashlib.sha256(raw_bytes).hexdigest()
    mime_type = (
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        if fmt == "xlsx"
        else "text/csv"
    )

    with transaction.atomic():
        dataset = Dataset.objects.select_for_update().get(pk=version.dataset_id)
        next_ver_num = dataset.current_version_number + 1
        new_version = DatasetVersion(
            dataset=dataset,
            version_number=next_ver_num,
            file_size_bytes=len(raw_bytes),
            file_hash_sha256=file_hash,
            mime_type=mime_type,
            row_count=len(df),
            column_count=len(df.columns),
            columns_metadata=sanitize_for_json(extract_columns_metadata(df)),
            is_original=False,
            source_version=version,
            notes=f"Cleaned version derived from v{version.version_number} ({len(applied_records) + len(created_custom_ops)} operation(s))",
            created_by=user,
        )
        new_version.file.save(f"cleaned_v{next_ver_num}.{fmt}", ContentFile(raw_bytes), save=False)
        new_version.save()

        dataset.current_version_number = next_ver_num
        dataset.save(update_fields=["current_version_number", "updated_at"])

        now = timezone.now()
        for op, affected, diff in applied_records:
            op.target_version = new_version
            op.actual_rows_affected = affected
            op.preview_diff = diff
            op.status = CleaningOperation.Status.APPLIED
            op.approved_by = op.approved_by or user
            op.applied_at = now
            op.save()

        for op_obj, affected, diff in created_custom_ops:
            op_obj.target_version = new_version
            op_obj.actual_rows_affected = affected
            op_obj.preview_diff = diff
            op_obj.status = CleaningOperation.Status.APPLIED
            op_obj.applied_at = now
            op_obj.save()

    # Automatically profile & assess quality of the new cleaned version
    run_profiling_for_version(new_version, force=True)
    new_assessment = run_quality_assessment_for_version(new_version, user=user)

    return {
        "new_version_id": str(new_version.id),
        "new_version_number": new_version.version_number,
        "operations_applied": len(applied_records) + len(created_custom_ops),
        "new_overall_dq_score": new_assessment.overall_dq_score,
    }
