"""Database model for ML and Statistical Anomaly Detection results."""

import uuid
from django.conf import settings
from django.db import models

from apps.core.models import TimestampedUUIDModel
from apps.datasets.models import DatasetVersion


class AnomalyResult(TimestampedUUIDModel):
    """Stores suspicious records flagged by Isolation Forest, LOF, IQR, and Z-score."""

    class ReviewStatus(models.TextChoices):
        PENDING = "pending", "Pending Review"
        CONFIRMED = "confirmed", "Confirmed Anomaly"
        DISMISSED = "dismissed", "Dismissed (Expected)"
        FALSE_POSITIVE = "false_positive", "False Positive"

    dataset_version = models.ForeignKey(
        DatasetVersion,
        on_delete=models.CASCADE,
        related_name="anomalies",
    )
    run_id = models.UUIDField(default=uuid.uuid4, db_index=True)
    row_index = models.PositiveIntegerField(db_index=True)
    record_snapshot = models.JSONField(default=dict)
    isolation_forest_score = models.FloatField(null=True, blank=True)
    lof_score = models.FloatField(null=True, blank=True)
    iqr_flagged = models.BooleanField(default=False)
    zscore_flagged = models.BooleanField(default=False)
    composite_anomaly_score = models.FloatField(default=0.0, db_index=True)
    methods_flagged = models.JSONField(default=list)
    affected_columns = models.JSONField(default=list)
    explanation = models.TextField()
    review_status = models.CharField(
        max_length=20,
        choices=ReviewStatus.choices,
        default=ReviewStatus.PENDING,
        db_index=True,
    )
    reviewer_notes = models.TextField(blank=True, default="")
    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="reviewed_anomalies",
    )
    reviewed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "anomaly_results"
        ordering = ["-composite_anomaly_score", "row_index"]
        indexes = [
            models.Index(fields=["dataset_version", "review_status"]),
            models.Index(fields=["dataset_version", "-composite_anomaly_score"]),
        ]

    def __str__(self) -> str:
        return f"Anomaly row {self.row_index} (score={self.composite_anomaly_score:.3f})"
