"""File validation utilities for CSV and Excel dataset uploads."""

import hashlib
import os
from io import BytesIO
from typing import Tuple
import openpyxl
import pandas as pd
from django.conf import settings
from apps.core.exceptions import InvalidFileError

ALLOWED_EXTENSIONS = {".csv", ".xlsx"}
ALLOWED_CSV_MIMES = {
    "text/csv",
    "application/csv",
    "text/plain",
    "application/vnd.ms-excel",
    "application/octet-stream",
    "",
}
ALLOWED_XLSX_MIMES = {
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    "application/zip",
    "application/octet-stream",
    "",
}


def compute_sha256(file_obj) -> str:
    """Compute SHA-256 hash of an uploaded file without mutating its cursor."""
    pos = file_obj.tell()
    file_obj.seek(0)
    hasher = hashlib.sha256()
    for chunk in iter(lambda: file_obj.read(8192), b""):
        hasher.update(chunk)
    file_obj.seek(pos)
    return hasher.hexdigest()


def validate_uploaded_dataset_file(uploaded_file) -> Tuple[str, str, pd.DataFrame]:
    """
    Validate file extension, size, magic signature, MIME type, and parseability.
    Returns (file_format, detected_mime, parsed_dataframe).
    """
    if uploaded_file is None:
        raise InvalidFileError("No file was provided.")

    filename = os.path.basename(uploaded_file.name or "")
    ext = os.path.splitext(filename)[1].lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise InvalidFileError(
            f"Unsupported file extension '{ext or 'none'}'. Only .csv and .xlsx files are allowed."
        )

    if uploaded_file.size <= 0:
        raise InvalidFileError("Uploaded file is empty.")

    if uploaded_file.size > settings.MAX_UPLOAD_SIZE_BYTES:
        raise InvalidFileError(
            f"File size ({uploaded_file.size / (1024 * 1024):.2f} MB) exceeds maximum allowed "
            f"limit of {settings.MAX_UPLOAD_SIZE_MB} MB."
        )

    content_type = (getattr(uploaded_file, "content_type", "") or "").split(";")[0].strip().lower()
    uploaded_file.seek(0)
    raw_bytes = uploaded_file.read()
    uploaded_file.seek(0)

    if ext == ".xlsx":
        if content_type and content_type not in ALLOWED_XLSX_MIMES:
            raise InvalidFileError(f"Invalid MIME type '{content_type}' for an Excel (.xlsx) file.")
        # OOXML .xlsx files are ZIP archives starting with PK\x03\x04
        if not raw_bytes.startswith(b"PK\x03\x04"):
            raise InvalidFileError("File signature does not match a valid .xlsx workbook.")
        try:
            wb = openpyxl.load_workbook(BytesIO(raw_bytes), read_only=True, data_only=True)
            wb.close()
            df = pd.read_excel(BytesIO(raw_bytes), engine="openpyxl")
        except Exception as exc:
            raise InvalidFileError(f"Failed to parse Excel workbook: {exc}") from exc
        file_format = "xlsx"
        mime_type = (
            content_type
            or "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        )
    else:
        if content_type and content_type not in ALLOWED_CSV_MIMES:
            raise InvalidFileError(f"Invalid MIME type '{content_type}' for a CSV file.")
        # Reject binary payloads disguised as .csv
        if raw_bytes.startswith((b"PK\x03\x04", b"%PDF", b"\x89PNG", b"\xff\xd8\xff", b"MZ")) or b"\x00" in raw_bytes[:4096]:
            raise InvalidFileError("Binary content detected inside .csv file.")
        df = None
        last_err = None
        for encoding in ("utf-8-sig", "utf-8", "latin-1"):
            try:
                text_stream = BytesIO(raw_bytes)
                df = pd.read_csv(text_stream, encoding=encoding)
                break
            except Exception as exc:
                last_err = exc
        if df is None:
            raise InvalidFileError(f"Failed to parse CSV file: {last_err}")
        file_format = "csv"
        mime_type = content_type or "text/csv"

    if df.empty and len(df.columns) == 0:
        raise InvalidFileError("Dataset contains no columns or rows.")
    if len(df) == 0:
        raise InvalidFileError("Dataset contains headers but 0 data rows.")

    # Normalize column names safely
    df.columns = [str(col).strip() or f"column_{idx}" for idx, col in enumerate(df.columns)]
    return file_format, mime_type, df
