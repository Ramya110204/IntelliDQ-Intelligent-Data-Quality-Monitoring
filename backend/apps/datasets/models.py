"""Database models for Datasets and DatasetVersions."""

import os
import uuid
from django.conf import settings
from django.db import models
from apps.core.models import TimestampedUUIDModel


def dataset_version_upload_path(instance: "DatasetVersion", filename: str) -> str:
    """Store originals separately from cleaned versions using safe UUID filenames."""
    ext = os.path.splitext(filename)[1].lower()
    if ext not in {".csv", ".xlsx"}:
        ext = f".{instance.dataset.file_format}"
    bucket = "originals" if instance.is_original else "cleaned"
    safe_name = f"v{instance.version_number}_{uuid.uuid4().hex[:12]}{ext}"
    return f"datasets/{bucket}/{instance.dataset_id}/{safe_name}"


class Dataset(TimestampedUUIDModel):
    """Logical dataset entity owned by a user, tracking version lineage."""

    class FileFormat(models.TextChoices):
        CSV = "csv", "CSV"
        XLSX = "xlsx", "Excel (XLSX)"

    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="datasets",
    )
    name = models.CharField(max_length=200)
    description = models.TextField(blank=True, default="")
    original_filename = models.CharField(max_length=255)
    file_format = models.CharField(max_length=10, choices=FileFormat.choices)
    current_version_number = models.PositiveIntegerField(default=1)
    is_archived = models.BooleanField(default=False, db_index=True)

    class Meta:
        db_table = "datasets"
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["owner", "created_at"]),
            models.Index(fields=["owner", "is_archived"]),
        ]

    def __str__(self) -> str:
        return f"{self.name} (v{self.current_version_number})"


class DatasetVersion(TimestampedUUIDModel):
    """Immutable snapshot of an uploaded or cleaned dataset file."""

    dataset = models.ForeignKey(
        Dataset,
        on_delete=models.CASCADE,
        related_name="versions",
    )
    version_number = models.PositiveIntegerField()
    file = models.FileField(upload_to=dataset_version_upload_path, max_length=500)
    file_size_bytes = models.BigIntegerField()
    file_hash_sha256 = models.CharField(max_length=64, db_index=True)
    mime_type = models.CharField(max_length=128, blank=True, default="")
    row_count = models.PositiveIntegerField(default=0)
    column_count = models.PositiveIntegerField(default=0)
    columns_metadata = models.JSONField(default=list, blank=True)
    is_original = models.BooleanField(default=True, db_index=True)
    source_version = models.ForeignKey(
        "self",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="derived_versions",
    )
    notes = models.TextField(blank=True, default="")
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        related_name="created_dataset_versions",
    )

    class Meta:
        db_table = "dataset_versions"
        ordering = ["-version_number", "-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["dataset", "version_number"],
                name="uq_dataset_version_number",
            ),
        ]
        indexes = [
            models.Index(fields=["dataset", "-version_number"]),
        ]

    def __str__(self) -> str:
        kind = "Original" if self.is_original else "Cleaned"
        return f"{self.dataset.name} v{self.version_number} ({kind})"
