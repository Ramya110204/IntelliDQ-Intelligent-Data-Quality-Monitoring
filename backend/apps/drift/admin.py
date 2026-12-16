"""Admin registration for DriftResult."""

from django.contrib import admin
from apps.drift.models import DriftResult


@admin.register(DriftResult)
class DriftResultAdmin(admin.ModelAdmin):
    list_display = ("reference_version", "target_version", "overall_drift_status", "drifted_columns_count", "created_at")
    list_filter = ("overall_drift_status",)
