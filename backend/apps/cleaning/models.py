"""Database model for Intelligent Data Cleaning operations and history."""

from django.conf import settings
from django.db import models

from apps.core.models import TimestampedUUIDModel
from apps.datasets.models import Dataset, DatasetVersion


class CleaningOperation(TimestampedUUIDModel):
    """Tracks recommended, approved, rejected, and applied cleaning steps."""

    class OperationType(models.TextChoices):
        MISSING_IMPUTATION = "missing_imputation", "Missing-Value Imputation"
        DUPLICATE_REMOVAL = "duplicate_removal", "Duplicate Removal"
        DTYPE_CORRECTION = "dtype_correction", "Data Type Correction"
        DATE_STANDARDIZATION = "date_standardization", "Date Format Standardization"
        CATEGORICAL_STANDARDIZATION = "categorical_standardization", "Categorical Standardization"
        INVALID_VALUE_HANDLING = "invalid_value_handling", "Invalid-Value Handling"
        OUTLIER_TREATMENT = "outlier_treatment", "Outlier Treatment"

    class Status(models.TextChoices):
        RECOMMENDED = "recommended", "Recommended"
        APPROVED = "approved", "Approved"
        REJECTED = "rejected", "Rejected"
        APPLIED = "applied", "Applied"
        FAILED = "failed", "Failed"

    dataset = models.ForeignKey(
        Dataset,
        on_delete=models.CASCADE,
        related_name="cleaning_operations",
    )
    source_version = models.ForeignKey(
        DatasetVersion,
        on_delete=models.CASCADE,
        related_name="source_cleaning_operations",
    )
    target_version = models.ForeignKey(
        DatasetVersion,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="resulting_cleaning_operations",
    )
    operation_type = models.CharField(max_length=40, choices=OperationType.choices, db_index=True)
    column_name = models.CharField(max_length=255, default="__dataset__")
    parameters = models.JSONField(default=dict)
    recommendation_reason = models.TextField(blank=True, default="")
    estimated_rows_affected = models.PositiveIntegerField(default=0)
    actual_rows_affected = models.PositiveIntegerField(null=True, blank=True)
    preview_diff = models.JSONField(default=dict, blank=True)
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.RECOMMENDED,
        db_index=True,
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        related_name="created_cleaning_operations",
    )
    approved_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="approved_cleaning_operations",
    )
    applied_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "cleaning_operations"
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["dataset", "status"]),
            models.Index(fields=["source_version", "status"]),
        ]

    def __str__(self) -> str:
        return f"{self.operation_type} on {self.column_name} [{self.status}]"
