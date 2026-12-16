"""Database model for Automated Data Profiling results."""

from django.db import models
from apps.core.models import TimestampedUUIDModel
from apps.datasets.models import DatasetVersion


class ProfilingResult(TimestampedUUIDModel):
    """Stores statistical and structural profiling results for a DatasetVersion."""

    dataset_version = models.OneToOneField(
        DatasetVersion,
        on_delete=models.CASCADE,
        related_name="profiling_result",
    )
    row_count = models.PositiveIntegerField(default=0)
    column_count = models.PositiveIntegerField(default=0)
    duplicate_row_count = models.PositiveIntegerField(default=0)
    missing_cells_count = models.PositiveIntegerField(default=0)
    missing_cells_pct = models.FloatField(default=0.0)
    memory_usage_bytes = models.BigIntegerField(default=0)
    column_profiles = models.JSONField(default=list)
    numerical_distributions = models.JSONField(default=dict)
    categorical_distributions = models.JSONField(default=dict)
    correlation_matrix = models.JSONField(default=dict)
    execution_time_ms = models.PositiveIntegerField(default=0)

    class Meta:
        db_table = "profiling_results"
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return f"Profile for {self.dataset_version}"
