"""Admin registration for Report model."""

from django.contrib import admin
from apps.reports.models import Report


@admin.register(Report)
class ReportAdmin(admin.ModelAdmin):
    list_display = ("title", "report_type", "report_format", "generated_by", "created_at")
    list_filter = ("report_type", "report_format")
