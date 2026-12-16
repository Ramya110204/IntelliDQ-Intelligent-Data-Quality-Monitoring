"""Anomalies URL routes."""

from django.urls import path
from apps.anomalies.views import AnomalyReviewView, AnomalyVersionView

urlpatterns = [
    path("versions/<uuid:version_id>/", AnomalyVersionView.as_view(), name="anomalies-version"),
    path("<uuid:anomaly_id>/review/", AnomalyReviewView.as_view(), name="anomalies-review"),
]
