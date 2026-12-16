"""Profiling URL routes."""

from django.urls import path
from apps.profiling.views import ProfilingRunView

urlpatterns = [
    path("versions/<uuid:version_id>/", ProfilingRunView.as_view(), name="profiling-version"),
]
