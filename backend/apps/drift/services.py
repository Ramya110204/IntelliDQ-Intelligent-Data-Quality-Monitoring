"""Statistical Data Drift Detection Engine (PSI, Kolmogorov-Smirnov, Chi-Square)."""

from typing import Any, Dict, List
import numpy as np
import pandas as pd
from scipy.stats import chi2_contingency, ks_2samp

from apps.core.json_utils import sanitize_for_json
from apps.datasets.loader import load_version_dataframe
from apps.datasets.models import DatasetVersion
from apps.drift.models import DriftResult

EPS = 1e-4


def _compute_psi(ref_probs: np.ndarray, cur_probs: np.ndarray) -> float:
    ref_safe = np.clip(ref_probs, EPS, None)
    cur_safe = np.clip(cur_probs, EPS, None)
    ref_safe = ref_safe / ref_safe.sum()
    cur_safe = cur_safe / cur_safe.sum()
    psi = float(np.sum((cur_safe - ref_safe) * np.log(cur_safe / ref_safe)))
    return round(max(0.0, psi), 4)


def compare_dataframes_drift(
    ref_df: pd.DataFrame,
    target_df: pd.DataFrame,
    psi_threshold: float = 0.25,
) -> Dict[str, Any]:
    """Compare reference and target DataFrames across shared columns."""
    ref_cols = set(map(str, ref_df.columns))
    target_cols = set(map(str, target_df.columns))
    shared_cols = [str(c) for c in ref_df.columns if str(c) in target_cols]
    schema_missing_in_target = sorted(ref_cols - target_cols)
    schema_new_in_target = sorted(target_cols - ref_cols)

    column_details: List[Dict[str, Any]] = []
    missing_rate_comparison: List[Dict[str, Any]] = []
    alerts: List[Dict[str, Any]] = []

    if schema_missing_in_target:
        alerts.append(
            {
                "severity": "high",
                "column": "__schema__",
                "message": f"Column(s) present in reference are missing in target: {', '.join(schema_missing_in_target)}",
            }
        )
    if schema_new_in_target:
        alerts.append(
            {
                "severity": "medium",
                "column": "__schema__",
                "message": f"New unexpected column(s) appeared in target: {', '.join(schema_new_in_target)}",
            }
        )

    significant_count = 0
    moderate_count = 0

    for col in shared_cols:
        ref_s = ref_df[col]
        tar_s = target_df[col]

        ref_missing_pct = round(float(ref_s.isna().mean()) * 100.0, 2) if len(ref_s) else 0.0
        tar_missing_pct = round(float(tar_s.isna().mean()) * 100.0, 2) if len(tar_s) else 0.0
        missing_delta = round(tar_missing_pct - ref_missing_pct, 2)
        missing_rate_comparison.append(
            {
                "column": col,
                "reference_missing_pct": ref_missing_pct,
                "target_missing_pct": tar_missing_pct,
                "delta_pct": missing_delta,
            }
        )
        if abs(missing_delta) >= 5.0:
            alerts.append(
                {
                    "severity": "medium" if abs(missing_delta) < 15.0 else "high",
                    "column": col,
                    "message": (
                        f"Missing-value rate in '{col}' shifted from {ref_missing_pct}% to "
                        f"{tar_missing_pct}% ({missing_delta:+.2f}%)."
                    ),
                }
            )

        ref_non_null = ref_s.dropna()
        tar_non_null = tar_s.dropna()
        if len(ref_non_null) == 0 or len(tar_non_null) == 0:
            continue

        is_numeric = pd.api.types.is_numeric_dtype(ref_s) and pd.api.types.is_numeric_dtype(tar_s)
        if not is_numeric:
            # Check if both parse predominantly as numeric
            r_num = pd.to_numeric(ref_non_null, errors="coerce")
            t_num = pd.to_numeric(tar_non_null, errors="coerce")
            if r_num.notna().mean() >= 0.85 and t_num.notna().mean() >= 0.85:
                is_numeric = True
                ref_non_null = r_num.dropna()
                tar_non_null = t_num.dropna()

        if is_numeric and not pd.api.types.is_bool_dtype(ref_s):
            ref_arr = ref_non_null.to_numpy(dtype=float)
            tar_arr = tar_non_null.to_numpy(dtype=float)

            # KS test
            ks_res = ks_2samp(ref_arr, tar_arr)
            ks_stat = round(float(ks_res.statistic), 4)
            ks_p = round(float(ks_res.pvalue), 6)

            # Quantile binning for PSI and comparable histogram
            quantiles = np.linspace(0, 1, 11)
            edges = np.unique(np.quantile(ref_arr, quantiles))
            if len(edges) < 3:
                min_e = min(float(ref_arr.min()), float(tar_arr.min()))
                max_e = max(float(ref_arr.max()), float(tar_arr.max()))
                if abs(max_e - min_e) < 1e-12:
                    max_e = min_e + 1.0
                edges = np.linspace(min_e, max_e, 6)
            else:
                edges[0] = min(float(edges[0]), float(tar_arr.min())) - 1e-6
                edges[-1] = max(float(edges[-1]), float(tar_arr.max())) + 1e-6

            ref_counts, _ = np.histogram(ref_arr, bins=edges)
            tar_counts, _ = np.histogram(tar_arr, bins=edges)
            ref_probs = ref_counts / max(ref_counts.sum(), 1)
            tar_probs = tar_counts / max(tar_counts.sum(), 1)
            psi = _compute_psi(ref_probs, tar_probs)

            if psi >= psi_threshold or (ks_p < 0.01 and ks_stat >= 0.2):
                status = DriftResult.DriftStatus.SIGNIFICANT
                significant_count += 1
            elif psi >= 0.10 or ks_p < 0.05:
                status = DriftResult.DriftStatus.MODERATE
                moderate_count += 1
            else:
                status = DriftResult.DriftStatus.NONE

            bin_labels = [f"{edges[i]:.2f}–{edges[i + 1]:.2f}" for i in range(len(ref_counts))]
            detail = {
                "column": col,
                "feature_type": "numeric",
                "psi": psi,
                "ks_statistic": ks_stat,
                "ks_p_value": ks_p,
                "chi2_statistic": None,
                "chi2_p_value": None,
                "drift_status": status,
                "reference_summary": {
                    "mean": float(np.mean(ref_arr)),
                    "std": float(np.std(ref_arr, ddof=1)) if len(ref_arr) > 1 else 0.0,
                    "median": float(np.median(ref_arr)),
                },
                "target_summary": {
                    "mean": float(np.mean(tar_arr)),
                    "std": float(np.std(tar_arr, ddof=1)) if len(tar_arr) > 1 else 0.0,
                    "median": float(np.median(tar_arr)),
                },
                "distribution_comparison": {
                    "labels": bin_labels,
                    "reference_pct": [round(float(p * 100.0), 2) for p in ref_probs],
                    "target_pct": [round(float(p * 100.0), 2) for p in tar_probs],
                },
            }
            column_details.append(detail)
            if status != DriftResult.DriftStatus.NONE:
                alerts.append(
                    {
                        "severity": "high" if status == DriftResult.DriftStatus.SIGNIFICANT else "medium",
                        "column": col,
                        "message": (
                            f"{status.title()} numeric drift on '{col}': PSI={psi:.3f}, "
                            f"KS stat={ks_stat:.3f} (p={ks_p:.4g})."
                        ),
                    }
                )
        else:
            # Categorical feature: Chi-square + PSI
            ref_str = ref_non_null.astype(str)
            tar_str = tar_non_null.astype(str)
            top_cats = list(ref_str.value_counts().head(12).index)
            extra_tar = [c for c in tar_str.value_counts().head(5).index if c not in top_cats]
            categories = top_cats + extra_tar[:3]

            ref_mapped = ref_str.where(ref_str.isin(categories), "__OTHER__")
            tar_mapped = tar_str.where(tar_str.isin(categories), "__OTHER__")
            all_cats = categories + (
                ["__OTHER__"]
                if ("__OTHER__" in ref_mapped.values or "__OTHER__" in tar_mapped.values)
                else []
            )

            ref_vc = ref_mapped.value_counts()
            tar_vc = tar_mapped.value_counts()
            ref_counts = np.array([int(ref_vc.get(c, 0)) for c in all_cats], dtype=float)
            tar_counts = np.array([int(tar_vc.get(c, 0)) for c in all_cats], dtype=float)

            ref_probs = ref_counts / max(ref_counts.sum(), 1.0)
            tar_probs = tar_counts / max(tar_counts.sum(), 1.0)
            psi = _compute_psi(ref_probs, tar_probs)

            chi2_stat = 0.0
            chi2_p = 1.0
            if len(all_cats) >= 2:
                contingency = np.vstack([ref_counts, tar_counts])
                # Remove all-zero columns before chi2_contingency
                valid_cols = contingency.sum(axis=0) > 0
                contingency = contingency[:, valid_cols]
                if contingency.shape[1] >= 2:
                    chi2_val, p_val, _, _ = chi2_contingency(contingency)
                    chi2_stat = round(float(chi2_val), 4)
                    chi2_p = round(float(p_val), 6)

            if psi >= psi_threshold or chi2_p < 0.001:
                status = DriftResult.DriftStatus.SIGNIFICANT
                significant_count += 1
            elif psi >= 0.10 or chi2_p < 0.05:
                status = DriftResult.DriftStatus.MODERATE
                moderate_count += 1
            else:
                status = DriftResult.DriftStatus.NONE

            column_details.append(
                {
                    "column": col,
                    "feature_type": "categorical",
                    "psi": psi,
                    "ks_statistic": None,
                    "ks_p_value": None,
                    "chi2_statistic": chi2_stat,
                    "chi2_p_value": chi2_p,
                    "drift_status": status,
                    "reference_summary": {"unique_count": int(ref_str.nunique())},
                    "target_summary": {"unique_count": int(tar_str.nunique())},
                    "distribution_comparison": {
                        "labels": all_cats,
                        "reference_pct": [round(float(p * 100.0), 2) for p in ref_probs],
                        "target_pct": [round(float(p * 100.0), 2) for p in tar_probs],
                    },
                }
            )
            if status != DriftResult.DriftStatus.NONE:
                alerts.append(
                    {
                        "severity": "high" if status == DriftResult.DriftStatus.SIGNIFICANT else "medium",
                        "column": col,
                        "message": (
                            f"{status.title()} categorical drift on '{col}': PSI={psi:.3f}, "
                            f"Chi2={chi2_stat:.2f} (p={chi2_p:.4g})."
                        ),
                    }
                )

    if significant_count > 0 or schema_missing_in_target:
        overall_status = DriftResult.DriftStatus.SIGNIFICANT
    elif moderate_count > 0:
        overall_status = DriftResult.DriftStatus.MODERATE
    else:
        overall_status = DriftResult.DriftStatus.NONE

    return sanitize_for_json(
        {
            "overall_drift_status": overall_status,
            "drifted_columns_count": significant_count + moderate_count,
            "total_compared_columns": len(column_details),
            "column_drift_details": column_details,
            "missing_rate_comparison": missing_rate_comparison,
            "alerts": alerts,
        }
    )


def run_drift_analysis(
    reference_version: DatasetVersion,
    target_version: DatasetVersion,
    user=None,
    psi_threshold: float = 0.25,
) -> DriftResult:
    """Compare two DatasetVersions and persist a DriftResult record."""
    ref_df = load_version_dataframe(reference_version)
    target_df = load_version_dataframe(target_version)
    outcome = compare_dataframes_drift(ref_df, target_df, psi_threshold=psi_threshold)
    return DriftResult.objects.create(
        reference_version=reference_version,
        target_version=target_version,
        psi_threshold_used=psi_threshold,
        created_by=user if user and getattr(user, "is_authenticated", False) else None,
        **outcome,
    )
