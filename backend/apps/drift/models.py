"""Database model for Data Drift Monitoring results."""

from django.conf import settings
from django.db import models

from apps.core.models import TimestampedUUIDModel
from apps.datasets.models import DatasetVersion


class DriftResult(TimestampedUUIDModel):
    """Stores statistical drift comparison between a reference and target DatasetVersion."""

    class DriftStatus(models.TextChoices):
        NONE = "none", "No Significant Drift"
        MODERATE = "moderate", "Moderate Drift"
        SIGNIFICANT = "significant", "Significant Drift"

    reference_version = models.ForeignKey(
        DatasetVersion,
        on_delete=models.CASCADE,
        related_name="drift_as_reference",
    )
    target_version = models.ForeignKey(
        DatasetVersion,
        on_delete=models.CASCADE,
        related_name="drift_as_target",
    )
    overall_drift_status = models.CharField(
        max_length=20,
        choices=DriftStatus.choices,
        default=DriftStatus.NONE,
        db_index=True,
    )
    drifted_columns_count = models.PositiveIntegerField(default=0)
    total_compared_columns = models.PositiveIntegerField(default=0)
    column_drift_details = models.JSONField(default=list)
    missing_rate_comparison = models.JSONField(default=list)
    alerts = models.JSONField(default=list)
    psi_threshold_used = models.FloatField(default=0.25)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        related_name="drift_results",
    )

    class Meta:
        db_table = "drift_results"
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["reference_version", "target_version"]),
            models.Index(fields=["overall_drift_status"]),
        ]

    def __str__(self) -> str:
        return f"Drift {self.reference_version} vs {self.target_version} [{self.overall_drift_status}]"
