"""Automated Data Profiling service using Pandas and NumPy."""

import time
import warnings
import numpy as np
import pandas as pd

from apps.core.json_utils import sanitize_for_json
from apps.datasets.loader import load_version_dataframe
from apps.datasets.models import DatasetVersion
from apps.profiling.models import ProfilingResult


def infer_semantic_type(series: pd.Series) -> str:
    """Infer semantic column type: boolean, numeric, datetime, categorical, or text."""
    if pd.api.types.is_bool_dtype(series):
        return "boolean"
    if pd.api.types.is_numeric_dtype(series):
        return "numeric"
    if pd.api.types.is_datetime64_any_dtype(series):
        return "datetime"

    non_null = series.dropna().astype(str).str.strip()
    non_null = non_null[non_null != ""]
    if len(non_null) == 0:
        return "categorical"

    # Check boolean-like strings
    bool_tokens = {"true", "false", "yes", "no", "0", "1", "y", "n"}
    lower_vals = set(non_null.str.lower().unique())
    if lower_vals and lower_vals.issubset(bool_tokens) and len(lower_vals) <= 2:
        return "boolean"

    # Check numeric strings (e.g. numeric column polluted with text values)
    numeric_coerced = pd.to_numeric(non_null, errors="coerce")
    if numeric_coerced.notna().mean() >= 0.8:
        return "numeric_dirty"

    # Check datetime strings
    sample = non_null.head(200)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        parsed_dt = pd.to_datetime(sample, errors="coerce", format="mixed")
    if parsed_dt.notna().mean() >= 0.8 and sample.str.contains(r"[-/:T]", regex=True).mean() >= 0.5:
        return "datetime"

    unique_ratio = non_null.nunique() / max(len(non_null), 1)
    avg_len = non_null.str.len().mean()
    if unique_ratio > 0.7 and avg_len > 30:
        return "text"
    return "categorical"


def profile_dataframe(df: pd.DataFrame) -> dict:
    """Compute comprehensive profiling statistics for an in-memory DataFrame."""
    start = time.perf_counter()
    row_count = int(len(df))
    col_count = int(len(df.columns))
    duplicate_row_count = int(df.duplicated().sum())
    missing_cells_count = int(df.isna().sum().sum())
    total_cells = max(row_count * col_count, 1)
    missing_cells_pct = round((missing_cells_count / total_cells) * 100.0, 2)
    memory_usage_bytes = int(df.memory_usage(deep=True).sum())

    column_profiles = []
    numerical_distributions = {}
    categorical_distributions = {}
    numeric_cols_for_corr = []

    for col in df.columns:
        series = df[col]
        col_name = str(col)
        inferred = infer_semantic_type(series)
        missing_count = int(series.isna().sum())
        missing_pct = round((missing_count / max(row_count, 1)) * 100.0, 2)
        non_null = series.dropna()
        unique_count = int(non_null.nunique())
        unique_pct = round((unique_count / max(len(non_null), 1)) * 100.0, 2) if len(non_null) else 0.0

        mode_val = None
        if len(non_null) > 0:
            modes = non_null.mode()
            if len(modes) > 0:
                mode_val = modes.iloc[0]

        profile = {
            "name": col_name,
            "pandas_dtype": str(series.dtype),
            "inferred_type": inferred,
            "row_count": row_count,
            "non_null_count": int(len(non_null)),
            "missing_count": missing_count,
            "missing_pct": missing_pct,
            "unique_count": unique_count,
            "unique_pct": unique_pct,
            "mode": mode_val,
            "mean": None,
            "median": None,
            "std": None,
            "min": None,
            "max": None,
            "q25": None,
            "q75": None,
            "iqr": None,
            "skewness": None,
            "zero_count": None,
            "negative_count": None,
            "top_values": [],
        }

        if inferred in {"numeric", "numeric_dirty"}:
            num_series = pd.to_numeric(series, errors="coerce").dropna()
            if len(num_series) > 0:
                q25 = float(num_series.quantile(0.25))
                q75 = float(num_series.quantile(0.75))
                profile.update(
                    {
                        "mean": float(num_series.mean()),
                        "median": float(num_series.median()),
                        "std": float(num_series.std(ddof=1)) if len(num_series) > 1 else 0.0,
                        "min": float(num_series.min()),
                        "max": float(num_series.max()),
                        "q25": q25,
                        "q75": q75,
                        "iqr": q75 - q25,
                        "skewness": float(num_series.skew()) if len(num_series) > 2 else 0.0,
                        "zero_count": int((num_series == 0).sum()),
                        "negative_count": int((num_series < 0).sum()),
                    }
                )
                if inferred == "numeric" and num_series.nunique() > 1:
                    numeric_cols_for_corr.append(col_name)

                # Histogram for numerical distribution
                n_bins = min(20, max(5, int(np.sqrt(len(num_series)))))
                counts, edges = np.histogram(num_series.to_numpy(dtype=float), bins=n_bins)
                bin_labels = [
                    f"{edges[i]:.2f} – {edges[i + 1]:.2f}" for i in range(len(counts))
                ]
                numerical_distributions[col_name] = {
                    "bin_edges": edges.tolist(),
                    "bin_labels": bin_labels,
                    "counts": counts.tolist(),
                }
        else:
            if len(non_null) > 0:
                vc = non_null.astype(str).value_counts().head(15)
                top_values = [
                    {
                        "value": str(idx),
                        "count": int(cnt),
                        "pct": round((int(cnt) / len(non_null)) * 100.0, 2),
                    }
                    for idx, cnt in vc.items()
                ]
                profile["top_values"] = top_values
                profile["min"] = str(non_null.astype(str).min())
                profile["max"] = str(non_null.astype(str).max())
                categorical_distributions[col_name] = {
                    "labels": [item["value"] for item in top_values],
                    "counts": [item["count"] for item in top_values],
                }

        column_profiles.append(profile)

    # Correlation analysis on numeric columns (cap at 25 columns for payload & chart clarity)
    correlation_matrix = {"columns": [], "pearson": [], "spearman": []}
    corr_cols = numeric_cols_for_corr[:25]
    if len(corr_cols) >= 2:
        num_df = df[corr_cols].apply(pd.to_numeric, errors="coerce")
        pearson_df = num_df.corr(method="pearson").fillna(0.0)
        spearman_df = num_df.corr(method="spearman").fillna(0.0)
        correlation_matrix = {
            "columns": corr_cols,
            "pearson": pearson_df.values.tolist(),
            "spearman": spearman_df.values.tolist(),
        }

    elapsed_ms = int((time.perf_counter() - start) * 1000)

    return sanitize_for_json(
        {
            "row_count": row_count,
            "column_count": col_count,
            "duplicate_row_count": duplicate_row_count,
            "missing_cells_count": missing_cells_count,
            "missing_cells_pct": missing_cells_pct,
            "memory_usage_bytes": memory_usage_bytes,
            "column_profiles": column_profiles,
            "numerical_distributions": numerical_distributions,
            "categorical_distributions": categorical_distributions,
            "correlation_matrix": correlation_matrix,
            "execution_time_ms": elapsed_ms,
        }
    )


def run_profiling_for_version(version: DatasetVersion, force: bool = False) -> ProfilingResult:
    """Run or fetch cached profiling result for a DatasetVersion."""
    if not force:
        existing = ProfilingResult.objects.filter(dataset_version=version).first()
        if existing is not None:
            return existing

    df = load_version_dataframe(version)
    data = profile_dataframe(df)
    result, _ = ProfilingResult.objects.update_or_create(
        dataset_version=version,
        defaults=data,
    )
    return result
