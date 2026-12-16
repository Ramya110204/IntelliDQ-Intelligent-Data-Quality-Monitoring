"""JSON serialization helpers for NumPy and Pandas outputs."""

import math
from datetime import date, datetime
from typing import Any
import numpy as np
import pandas as pd


def sanitize_for_json(value: Any) -> Any:
    """Recursively convert NumPy/Pandas scalars, NaN/Inf, and timestamps to JSON-safe Python objects."""
    if value is None:
        return None
    if isinstance(value, dict):
        return {str(k): sanitize_for_json(v) for k, v in value.items()}
    if isinstance(value, (list, tuple, set)):
        return [sanitize_for_json(item) for item in value]
    if isinstance(value, np.ndarray):
        return [sanitize_for_json(item) for item in value.tolist()]
    if isinstance(value, (np.integer,)):
        return int(value)
    if isinstance(value, (np.floating, float)):
        f_val = float(value)
        if math.isnan(f_val) or math.isinf(f_val):
            return None
        return round(f_val, 6)
    if isinstance(value, (np.bool_, bool)):
        return bool(value)
    if isinstance(value, (pd.Timestamp, datetime, date)):
        if pd.isna(value):
            return None
        return value.isoformat()
    if pd.isna(value) if not isinstance(value, (str, bytes)) else False:
        return None
    return value
