"""Database models for QualityAssessments and QualityIssues."""

from django.conf import settings
from django.db import models
from django.db.models import Q

from apps.core.models import TimestampedUUIDModel
from apps.datasets.models import DatasetVersion


class QualityAssessment(TimestampedUUIDModel):
    """Stores dimensional and weighted overall data quality scores for a DatasetVersion."""

    dataset_version = models.ForeignKey(
        DatasetVersion,
        on_delete=models.CASCADE,
        related_name="quality_assessments",
    )
    completeness_score = models.FloatField()
    uniqueness_score = models.FloatField()
    validity_score = models.FloatField()
    consistency_score = models.FloatField()
    accuracy_validation_score = models.FloatField()
    overall_dq_score = models.FloatField(db_index=True)

    weights_used = models.JSONField(default=dict)
    ge_validation_summary = models.JSONField(default=dict, blank=True)
    custom_rules_applied = models.JSONField(default=list, blank=True)
    total_issues_count = models.PositiveIntegerField(default=0)
    invalid_records_count = models.PositiveIntegerField(default=0)
    scoring_methodology_notes = models.TextField()
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        related_name="quality_assessments",
    )

    class Meta:
        db_table = "quality_assessments"
        ordering = ["-created_at"]
        constraints = [
            models.CheckConstraint(
                condition=Q(completeness_score__gte=0.0) & Q(completeness_score__lte=100.0),
                name="chk_completeness_0_100",
            ),
            models.CheckConstraint(
                condition=Q(uniqueness_score__gte=0.0) & Q(uniqueness_score__lte=100.0),
                name="chk_uniqueness_0_100",
            ),
            models.CheckConstraint(
                condition=Q(validity_score__gte=0.0) & Q(validity_score__lte=100.0),
                name="chk_validity_0_100",
            ),
            models.CheckConstraint(
                condition=Q(consistency_score__gte=0.0) & Q(consistency_score__lte=100.0),
                name="chk_consistency_0_100",
            ),
            models.CheckConstraint(
                condition=Q(accuracy_validation_score__gte=0.0) & Q(accuracy_validation_score__lte=100.0),
                name="chk_accuracy_0_100",
            ),
            models.CheckConstraint(
                condition=Q(overall_dq_score__gte=0.0) & Q(overall_dq_score__lte=100.0),
                name="chk_overall_dq_0_100",
            ),
        ]

    def __str__(self) -> str:
        return f"DQ {self.overall_dq_score:.2f} for {self.dataset_version}"


class QualityIssue(TimestampedUUIDModel):
    """Individual data quality issue identified during assessment."""

    class IssueType(models.TextChoices):
        MISSING_VALUE = "missing_value", "Missing Value"
        DUPLICATE_RECORD = "duplicate_record", "Duplicate Record"
        INVALID_VALUE = "invalid_value", "Invalid Value"
        INCONSISTENT_FORMAT = "inconsistent_format", "Inconsistent Format"
        OUT_OF_RANGE = "out_of_range", "Out-of-Range Value"
        VALIDATION_ERROR = "validation_error", "Validation Error"

    class Severity(models.TextChoices):
        LOW = "low", "Low"
        MEDIUM = "medium", "Medium"
        HIGH = "high", "High"
        CRITICAL = "critical", "Critical"

    assessment = models.ForeignKey(
        QualityAssessment,
        on_delete=models.CASCADE,
        related_name="issues",
    )
    column_name = models.CharField(max_length=255, blank=True, default="__dataset__")
    issue_type = models.CharField(max_length=32, choices=IssueType.choices, db_index=True)
    severity = models.CharField(max_length=16, choices=Severity.choices, db_index=True)
    affected_rows_count = models.PositiveIntegerField(default=0)
    affected_percentage = models.FloatField(default=0.0)
    sample_row_indices = models.JSONField(default=list, blank=True)
    sample_values = models.JSONField(default=list, blank=True)
    rule_name = models.CharField(max_length=150)
    description = models.TextField()
    recommended_action = models.TextField(blank=True, default="")

    class Meta:
        db_table = "quality_issues"
        ordering = ["-affected_rows_count", "column_name"]
        indexes = [
            models.Index(fields=["assessment", "issue_type"]),
            models.Index(fields=["assessment", "severity"]),
        ]

    def __str__(self) -> str:
        return f"[{self.severity}] {self.column_name}: {self.issue_type}"
