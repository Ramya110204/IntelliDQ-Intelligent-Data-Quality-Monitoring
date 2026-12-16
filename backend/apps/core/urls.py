"""Core URL routes."""

from django.urls import path
from apps.core.views import AuditLogListView

urlpatterns = [
    path("logs/", AuditLogListView.as_view(), name="audit-log-list"),
]
