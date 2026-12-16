"""Admin registration for AnomalyResult."""

from django.contrib import admin
from apps.anomalies.models import AnomalyResult


@admin.register(AnomalyResult)
class AnomalyResultAdmin(admin.ModelAdmin):
    list_display = ("dataset_version", "row_index", "composite_anomaly_score", "review_status", "created_at")
    list_filter = ("review_status", "iqr_flagged", "zscore_flagged")
