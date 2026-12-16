"""Admin registration for CleaningOperation."""

from django.contrib import admin
from apps.cleaning.models import CleaningOperation


@admin.register(CleaningOperation)
class CleaningOperationAdmin(admin.ModelAdmin):
    list_display = ("dataset", "operation_type", "column_name", "status", "estimated_rows_affected", "created_at")
    list_filter = ("operation_type", "status")
