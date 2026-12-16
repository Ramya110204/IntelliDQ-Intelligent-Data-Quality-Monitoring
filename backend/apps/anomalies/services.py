"""ML & Statistical Anomaly Detection Engine (Isolation Forest, LOF, IQR, Z-score)."""

import uuid
from typing import Any, Dict, List
import numpy as np
import pandas as pd
from django.db import transaction
from sklearn.ensemble import IsolationForest
from sklearn.neighbors import LocalOutlierFactor
from sklearn.preprocessing import StandardScaler

from apps.core.json_utils import sanitize_for_json
from apps.datasets.loader import load_version_dataframe
from apps.datasets.models import DatasetVersion
from apps.anomalies.models import AnomalyResult

MAX_STORED_ANOMALIES = 1000
LOF_EXACT_ROW_LIMIT = 25000
LOF_FIT_SAMPLE_SIZE = 15000


def _min_max_normalize(arr: np.ndarray) -> np.ndarray:
    if len(arr) == 0:
        return arr
    min_v = float(np.min(arr))
    max_v = float(np.max(arr))
    if max_v - min_v < 1e-12:
        return np.zeros_like(arr, dtype=float)
    return (arr - min_v) / (max_v - min_v)


def detect_anomalies_in_dataframe(
    df: pd.DataFrame,
    contamination: float = 0.05,
    z_threshold: float = 3.0,
    iqr_multiplier: float = 1.5,
) -> Dict[str, Any]:
    """
    Run Isolation Forest, Local Outlier Factor, IQR, and Z-score anomaly detection.
    Vectorized for large datasets (100k+ rows); never modifies or deletes rows.
    """
    numeric_cols: List[str] = []
    working_num_df = pd.DataFrame(index=df.index)

    for col in df.columns:
        col_name = str(col)
        if pd.api.types.is_bool_dtype(df[col]):
            continue
        if pd.api.types.is_numeric_dtype(df[col]):
            series = pd.to_numeric(df[col], errors="coerce")
        else:
            non_null = df[col].dropna()
            if len(non_null) == 0:
                continue
            coerced = pd.to_numeric(non_null, errors="coerce")
            if coerced.notna().mean() < 0.8:
                continue
            series = pd.to_numeric(df[col], errors="coerce")

        if series.dropna().nunique() > 1:
            numeric_cols.append(col_name)
            working_num_df[col_name] = series

    if not numeric_cols or len(df) < 3:
        return {
            "numeric_columns_used": numeric_cols,
            "total_rows": len(df),
            "anomalies_count": 0,
            "stored_anomalies_count": 0,
            "method_counts": {
                "isolation_forest": 0,
                "local_outlier_factor": 0,
                "iqr": 0,
                "zscore": 0,
            },
            "anomalies": [],
            "message": "Insufficient numeric columns or rows for multivariate anomaly detection.",
        }

    # Build imputed & scaled matrix for ML models
    filled_df = working_num_df.copy()
    col_stats: List[Dict[str, float]] = []
    for col_name in numeric_cols:
        col_series = working_num_df[col_name].dropna()
        med = float(col_series.median())
        mean = float(col_series.mean())
        std = float(col_series.std(ddof=1)) if len(col_series) > 1 else 0.0
        q1 = float(col_series.quantile(0.25))
        q3 = float(col_series.quantile(0.75))
        iqr = q3 - q1
        col_stats.append(
            {
                "name": col_name,
                "median": med,
                "mean": mean,
                "std": std,
                "iqr": iqr,
                "lower_fence": q1 - iqr_multiplier * iqr,
                "upper_fence": q3 + iqr_multiplier * iqr,
            }
        )
        filled_df[col_name] = filled_df[col_name].fillna(med)

    raw_num_matrix = working_num_df.to_numpy(dtype=float)
    X_scaled = StandardScaler().fit_transform(filled_df.to_numpy(dtype=float))
    n_rows, n_cols = X_scaled.shape
    effective_contamination = min(0.45, max(0.01, float(contamination)))

    # 1. Isolation Forest
    if_labels = np.ones(n_rows, dtype=int)
    if_norm_scores = np.zeros(n_rows, dtype=float)
    if n_rows >= 5:
        iso = IsolationForest(
            contamination=effective_contamination,
            n_estimators=120,
            max_samples=min(2048, n_rows) if n_rows > 10000 else "auto",
            random_state=42,
            n_jobs=-1,
        )
        if_labels = iso.fit_predict(X_scaled)
        if_norm_scores = _min_max_normalize(-iso.decision_function(X_scaled))

    # 2. Local Outlier Factor (exact for <= 25k rows; novelty-fit on 15k reference sample for larger datasets)
    lof_labels = np.ones(n_rows, dtype=int)
    lof_norm_scores = np.zeros(n_rows, dtype=float)
    if n_rows >= 5:
        n_neighbors = min(20, max(2, n_rows - 1))
        if n_rows <= LOF_EXACT_ROW_LIMIT:
            lof = LocalOutlierFactor(
                n_neighbors=n_neighbors,
                contamination=effective_contamination,
                n_jobs=-1,
            )
            lof_labels = lof.fit_predict(X_scaled)
            lof_norm_scores = _min_max_normalize(-lof.negative_outlier_factor_)
        else:
            rng = np.random.default_rng(42)
            sample_idx = rng.choice(n_rows, size=LOF_FIT_SAMPLE_SIZE, replace=False)
            lof = LocalOutlierFactor(
                n_neighbors=20,
                contamination=effective_contamination,
                novelty=True,
                n_jobs=-1,
            )
            lof.fit(X_scaled[sample_idx])
            lof_labels = lof.predict(X_scaled)
            lof_norm_scores = _min_max_normalize(-lof.score_samples(X_scaled))

    # 3 & 4. Vectorized IQR and Z-score across all numeric columns
    iqr_flags = np.zeros((n_rows, n_cols), dtype=bool)
    z_flags = np.zeros((n_rows, n_cols), dtype=bool)
    z_values = np.zeros((n_rows, n_cols), dtype=float)

    for j, st in enumerate(col_stats):
        col_arr = raw_num_matrix[:, j]
        valid = ~np.isnan(col_arr)
        if st["iqr"] > 0:
            iqr_flags[valid, j] = (col_arr[valid] < st["lower_fence"]) | (col_arr[valid] > st["upper_fence"])
        if st["std"] > 1e-12:
            zv = np.zeros(n_rows, dtype=float)
            zv[valid] = np.abs(col_arr[valid] - st["mean"]) / st["std"]
            z_values[:, j] = zv
            z_flags[:, j] = zv > z_threshold

    is_if_arr = if_labels == -1
    is_lof_arr = lof_labels == -1
    is_iqr_arr = iqr_flags.any(axis=1)
    is_z_arr = z_flags.any(axis=1)
    flagged_mask = is_if_arr | is_lof_arr | is_iqr_arr | is_z_arr

    method_counts = {
        "isolation_forest": int(is_if_arr.sum()),
        "local_outlier_factor": int(is_lof_arr.sum()),
        "iqr": int(is_iqr_arr.sum()),
        "zscore": int(is_z_arr.sum()),
    }

    flagged_positions = np.flatnonzero(flagged_mask)
    total_flagged = int(len(flagged_positions))
    if total_flagged == 0:
        return sanitize_for_json(
            {
                "numeric_columns_used": numeric_cols,
                "total_rows": n_rows,
                "anomalies_count": 0,
                "stored_anomalies_count": 0,
                "method_counts": method_counts,
                "anomalies": [],
                "message": f"No anomalies detected across {n_rows:,} rows.",
            }
        )

    # Vectorized composite score so we only materialize full explanations for top MAX_STORED_ANOMALIES
    stat_hits = (iqr_flags[flagged_positions] | z_flags[flagged_positions]).sum(axis=1)
    stat_bonus = np.where(is_iqr_arr[flagged_positions] | is_z_arr[flagged_positions], 0.3, 0.0)
    stat_ratio = np.minimum(1.0, (stat_hits / max(n_cols, 1)) + stat_bonus)
    composite_scores = (
        0.35 * if_norm_scores[flagged_positions]
        + 0.35 * lof_norm_scores[flagged_positions]
        + 0.30 * stat_ratio
    )

    order = np.argsort(-composite_scores)[:MAX_STORED_ANOMALIES]
    top_positions = flagged_positions[order]
    top_scores = composite_scores[order]

    anomalies: List[Dict[str, Any]] = []
    df_columns_str = [str(c) for c in df.columns]

    for k, pos in enumerate(top_positions):
        is_if = bool(is_if_arr[pos])
        is_lof = bool(is_lof_arr[pos])
        is_iqr = bool(is_iqr_arr[pos])
        is_z = bool(is_z_arr[pos])

        methods = []
        if is_if:
            methods.append("Isolation Forest")
        if is_lof:
            methods.append("Local Outlier Factor")
        if is_iqr:
            methods.append("IQR")
        if is_z:
            methods.append("Z-Score")

        row_iqr_idx = [j for j in range(n_cols) if bool(iqr_flags[pos, j])]
        row_z_idx = [j for j in range(n_cols) if bool(z_flags[pos, j])]
        affected_idx = list(dict.fromkeys(row_iqr_idx + row_z_idx))
        if not affected_idx:
            col_z_pairs = sorted(
                ((j, float(z_values[pos, j])) for j in range(n_cols)),
                key=lambda item: item[1],
                reverse=True,
            )
            affected_idx = [j for j, zv in col_z_pairs[:2] if zv >= 1.2] or [col_z_pairs[0][0]]

        affected = [numeric_cols[j] for j in affected_idx]
        reasons = []
        for j in affected_idx:
            raw_val = raw_num_matrix[pos, j]
            if np.isnan(raw_val):
                continue
            st = col_stats[j]
            zv = float(z_values[pos, j])
            detail_parts = []
            if j in row_z_idx:
                detail_parts.append(f"Z-score={zv:.2f} > {z_threshold}")
            if j in row_iqr_idx:
                detail_parts.append(
                    f"outside IQR fence [{st['lower_fence']:.2f}, {st['upper_fence']:.2f}]"
                )
            if not detail_parts:
                detail_parts.append(f"multivariate deviation (Z={zv:.2f}, median={st['median']:.2f})")
            reasons.append(f"{st['name']}={float(raw_val):.4g} ({'; '.join(detail_parts)})")

        explanation = (
            f"Flagged by {', '.join(methods)}. "
            + (
                "Key drivers: " + " | ".join(reasons)
                if reasons
                else "Multivariate feature combination deviates from local neighborhood."
            )
        )

        row_vals = df.iloc[pos]
        snapshot = {col_s: row_vals.iloc[ci] for ci, col_s in enumerate(df_columns_str)}
        idx_val = df.index[pos]

        anomalies.append(
            {
                "row_index": int(idx_val) if isinstance(idx_val, (int, np.integer)) else int(pos),
                "record_snapshot": snapshot,
                "isolation_forest_score": round(float(if_norm_scores[pos]), 4),
                "lof_score": round(float(lof_norm_scores[pos]), 4),
                "iqr_flagged": is_iqr,
                "zscore_flagged": is_z,
                "composite_anomaly_score": round(float(top_scores[k]), 4),
                "methods_flagged": methods,
                "affected_columns": affected,
                "explanation": explanation,
            }
        )

    msg = f"Detected {total_flagged:,} suspicious record(s) across {len(numeric_cols)} numeric feature(s)."
    if total_flagged > MAX_STORED_ANOMALIES:
        msg += f" Showing top {MAX_STORED_ANOMALIES:,} highest-scoring anomalies for review."

    return sanitize_for_json(
        {
            "numeric_columns_used": numeric_cols,
            "total_rows": n_rows,
            "anomalies_count": total_flagged,
            "stored_anomalies_count": len(anomalies),
            "method_counts": method_counts,
            "anomalies": anomalies,
            "message": msg,
        }
    )


def run_anomaly_detection_for_version(
    version: DatasetVersion,
    contamination: float = 0.05,
    z_threshold: float = 3.0,
    iqr_multiplier: float = 1.5,
) -> Dict[str, Any]:
    """Run anomaly detection on a DatasetVersion and persist AnomalyResult rows without deleting any data."""
    df = load_version_dataframe(version)
    outcome = detect_anomalies_in_dataframe(
        df,
        contamination=contamination,
        z_threshold=z_threshold,
        iqr_multiplier=iqr_multiplier,
    )
    run_id = uuid.uuid4()

    with transaction.atomic():
        AnomalyResult.objects.filter(dataset_version=version).delete()
        objs = [
            AnomalyResult(
                dataset_version=version,
                run_id=run_id,
                **item,
            )
            for item in outcome["anomalies"]
        ]
        if objs:
            AnomalyResult.objects.bulk_create(objs, batch_size=500)

    return {
        "run_id": str(run_id),
        "numeric_columns_used": outcome["numeric_columns_used"],
        "total_rows": outcome["total_rows"],
        "anomalies_count": outcome["anomalies_count"],
        "stored_anomalies_count": outcome["stored_anomalies_count"],
        "method_counts": outcome["method_counts"],
        "message": outcome["message"],
    }
