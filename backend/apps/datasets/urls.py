"""URL routes for datasets."""

from django.urls import path
from apps.datasets.views import (
    DatasetDetailView,
    DatasetListView,
    DatasetNewVersionUploadView,
    DatasetUploadView,
    DatasetVersionDownloadView,
    DatasetVersionListView,
    DatasetVersionPreviewView,
)

urlpatterns = [
    path("", DatasetListView.as_view(), name="dataset-list"),
    path("upload/", DatasetUploadView.as_view(), name="dataset-upload"),
    path("<uuid:pk>/", DatasetDetailView.as_view(), name="dataset-detail"),
    path("<uuid:pk>/versions/", DatasetVersionListView.as_view(), name="dataset-version-list"),
    path(
        "<uuid:pk>/versions/upload/",
        DatasetNewVersionUploadView.as_view(),
        name="dataset-version-upload",
    ),
    path(
        "versions/<uuid:version_id>/preview/",
        DatasetVersionPreviewView.as_view(),
        name="dataset-version-preview",
    ),
    path(
        "versions/<uuid:version_id>/download/",
        DatasetVersionDownloadView.as_view(),
        name="dataset-version-download",
    ),
]
