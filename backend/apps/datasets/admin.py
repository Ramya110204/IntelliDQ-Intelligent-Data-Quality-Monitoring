"""Admin registration for Dataset models."""

from django.contrib import admin
from apps.datasets.models import Dataset, DatasetVersion


@admin.register(Dataset)
class DatasetAdmin(admin.ModelAdmin):
    list_display = ("name", "owner", "file_format", "current_version_number", "is_archived", "created_at")
    list_filter = ("file_format", "is_archived")
    search_fields = ("name", "original_filename", "owner__username")


@admin.register(DatasetVersion)
class DatasetVersionAdmin(admin.ModelAdmin):
    list_display = ("dataset", "version_number", "is_original", "row_count", "column_count", "created_at")
    list_filter = ("is_original",)
