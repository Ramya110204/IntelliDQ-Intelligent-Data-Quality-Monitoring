"""Quality URL routes."""

from django.urls import path
from apps.quality.views import QualityAssessmentView, ScoringFormulaInfoView

urlpatterns = [
    path("versions/<uuid:version_id>/", QualityAssessmentView.as_view(), name="quality-version"),
    path("scoring-info/", ScoringFormulaInfoView.as_view(), name="quality-scoring-info"),
]
