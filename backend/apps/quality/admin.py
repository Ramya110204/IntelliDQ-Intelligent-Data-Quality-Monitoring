"""Admin registration for Quality models."""

from django.contrib import admin
from apps.quality.models import QualityAssessment, QualityIssue


@admin.register(QualityAssessment)
class QualityAssessmentAdmin(admin.ModelAdmin):
    list_display = ("dataset_version", "overall_dq_score", "total_issues_count", "created_at")


@admin.register(QualityIssue)
class QualityIssueAdmin(admin.ModelAdmin):
    list_display = ("assessment", "column_name", "issue_type", "severity", "affected_rows_count")
    list_filter = ("issue_type", "severity")
