"""Admin registration for User model."""

from django.contrib import admin
from django.contrib.auth.admin import UserAdmin
from apps.accounts.models import User


@admin.register(User)
class CustomUserAdmin(UserAdmin):
    list_display = ("username", "email", "role", "organization", "is_active", "created_at")
    list_filter = ("role", "is_active", "is_staff")
    fieldsets = UserAdmin.fieldsets + (
        (
            "IntelliDQ Settings",
            {
                "fields": (
                    "role",
                    "organization",
                    "job_title",
                    "default_dq_weights",
                    "anomaly_contamination",
                    "drift_psi_threshold",
                )
            },
        ),
    )
