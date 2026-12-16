"""Cleaning URL routes."""

from django.urls import path
from apps.cleaning.views import (
    CleaningApplyView,
    CleaningOperationDecisionView,
    CleaningPreviewView,
    CleaningVersionView,
)

urlpatterns = [
    path("versions/<uuid:version_id>/", CleaningVersionView.as_view(), name="cleaning-version"),
    path(
        "versions/<uuid:version_id>/preview/",
        CleaningPreviewView.as_view(),
        name="cleaning-preview",
    ),
    path(
        "versions/<uuid:version_id>/apply/",
        CleaningApplyView.as_view(),
        name="cleaning-apply",
    ),
    path(
        "operations/<uuid:operation_id>/<str:decision>/",
        CleaningOperationDecisionView.as_view(),
        name="cleaning-decision",
    ),
]
