"""Custom User model with Role-Based Access Control and configurable DQ weights."""

import uuid
from django.contrib.auth.models import AbstractUser
from django.db import models


def default_dq_weights() -> dict:
    return {
        "completeness": 0.25,
        "uniqueness": 0.20,
        "validity": 0.20,
        "consistency": 0.20,
        "accuracy": 0.15,
    }


class User(AbstractUser):
    """Platform user supporting RBAC and personalized DQ scoring preferences."""

    class Role(models.TextChoices):
        ADMIN = "admin", "Administrator"
        ANALYST = "analyst", "Data Analyst"
        VIEWER = "viewer", "Viewer (Read-Only)"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    email = models.EmailField(unique=True)
    role = models.CharField(max_length=20, choices=Role.choices, default=Role.ANALYST, db_index=True)
    organization = models.CharField(max_length=150, blank=True, default="")
    job_title = models.CharField(max_length=120, blank=True, default="")
    default_dq_weights = models.JSONField(default=default_dq_weights)
    anomaly_contamination = models.FloatField(default=0.05)
    drift_psi_threshold = models.FloatField(default=0.25)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "users"
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return f"{self.username} ({self.role})"
