"""Reports URL routes."""

from django.urls import path
from apps.reports.views import ReportDeleteView, ReportDownloadView, ReportListGenerateView

urlpatterns = [
    path("", ReportListGenerateView.as_view(), name="report-list-generate"),
    path("<uuid:report_id>/download/", ReportDownloadView.as_view(), name="report-download"),
    path("<uuid:pk>/", ReportDeleteView.as_view(), name="report-delete"),
]
