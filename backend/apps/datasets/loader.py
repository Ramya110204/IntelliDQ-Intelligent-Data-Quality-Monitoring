"""Dataset reading, metadata extraction, and file export utilities."""

from io import BytesIO
from pathlib import Path
from typing import List
import pandas as pd

from apps.core.exceptions import DatasetProcessingError
from apps.datasets.models import DatasetVersion


def extract_columns_metadata(df: pd.DataFrame) -> List[dict]:
    """Extract lightweight column metadata stored on DatasetVersion."""
    meta = []
    for col in df.columns:
        series = df[col]
        meta.append(
            {
                "name": str(col),
                "dtype": str(series.dtype),
                "null_count": int(series.isna().sum()),
                "unique_count": int(series.nunique(dropna=True)),
            }
        )
    return meta


def load_version_dataframe(version: DatasetVersion) -> pd.DataFrame:
    """Load a DatasetVersion's stored file into a Pandas DataFrame without modifying the file."""
    file_path = Path(version.file.path)
    if not file_path.exists():
        raise DatasetProcessingError(f"Dataset file missing on disk for version {version.id}.")

    ext = file_path.suffix.lower()
    try:
        if ext == ".xlsx":
            df = pd.read_excel(file_path, engine="openpyxl")
        else:
            df = None
            for encoding in ("utf-8-sig", "utf-8", "latin-1"):
                try:
                    df = pd.read_csv(file_path, encoding=encoding)
                    break
                except UnicodeDecodeError:
                    continue
            if df is None:
                df = pd.read_csv(file_path, encoding="utf-8", errors="replace")
    except Exception as exc:
        raise DatasetProcessingError(f"Error loading dataset version: {exc}") from exc

    df.columns = [str(col).strip() or f"column_{idx}" for idx, col in enumerate(df.columns)]
    return df


def dataframe_to_bytes(df: pd.DataFrame, file_format: str) -> bytes:
    """Serialize a DataFrame to CSV or XLSX bytes."""
    buffer = BytesIO()
    if file_format == "xlsx":
        with pd.ExcelWriter(buffer, engine="openpyxl") as writer:
            df.to_excel(writer, index=False, sheet_name="Data")
    else:
        csv_text = df.to_csv(index=False)
        buffer.write(csv_text.encode("utf-8"))
    buffer.seek(0)
    return buffer.getvalue()
