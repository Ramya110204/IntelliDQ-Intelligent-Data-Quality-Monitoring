"""Drift URL routes."""

from django.urls import path
from apps.drift.views import DriftDetailView, DriftListAndCompareView

urlpatterns = [
    path("", DriftListAndCompareView.as_view(), name="drift-list-compare"),
    path("<uuid:pk>/", DriftDetailView.as_view(), name="drift-detail"),
]
