"""Database model for generated analytical Reports."""

import os
import uuid
from django.conf import settings
from django.db import models

from apps.core.models import TimestampedUUIDModel
from apps.datasets.models import Dataset, DatasetVersion
from apps.drift.models import DriftResult


def report_upload_path(instance: "Report", filename: str) -> str:
    ext = os.path.splitext(filename)[1].lower() or f".{instance.report_format}"
    return f"reports/{instance.report_type}/{uuid.uuid4().hex[:12]}{ext}"


class Report(TimestampedUUIDModel):
    """Stores metadata and file references for downloadable PDF/Excel/CSV reports."""

    class ReportType(models.TextChoices):
        PROFILING = "profiling", "Dataset Profiling Report"
        QUALITY = "quality", "Data Quality Assessment Report"
        ANOMALY = "anomaly", "Anomaly Detection Report"
        DRIFT = "drift", "Data Drift Report"
        CLEANING_HISTORY = "cleaning_history", "Cleaning History Report"
        BEFORE_AFTER = "before_after", "Before-and-After Comparison Report"

    class ReportFormat(models.TextChoices):
        PDF = "pdf", "PDF"
        XLSX = "xlsx", "Excel (XLSX)"
        CSV = "csv", "CSV"

    dataset = models.ForeignKey(
        Dataset,
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="reports",
    )
    dataset_version = models.ForeignKey(
        DatasetVersion,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="reports",
    )
    drift_result = models.ForeignKey(
        DriftResult,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="reports",
    )
    report_type = models.CharField(max_length=32, choices=ReportType.choices, db_index=True)
    report_format = models.CharField(max_length=10, choices=ReportFormat.choices)
    title = models.CharField(max_length=255)
    file = models.FileField(upload_to=report_upload_path, max_length=500)
    summary_metadata = models.JSONField(default=dict, blank=True)
    generated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        related_name="generated_reports",
    )

    class Meta:
        db_table = "reports"
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["generated_by", "created_at"]),
            models.Index(fields=["report_type"]),
        ]

    def __str__(self) -> str:
        return f"{self.title} ({self.report_format.upper()})"
