"""Serializers, views, and URLs for Data Quality Assessment & Scoring."""

from django.shortcuts import get_object_or_404
from rest_framework import permissions, serializers, status
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.serializers import validate_dq_weights_dict
from apps.core.audit import log_audit_event
from apps.core.permissions import IsOwnerOrAdmin
from apps.datasets.models import DatasetVersion
from apps.quality.models import QualityAssessment, QualityIssue
from apps.quality.scoring_engine import DEFAULT_WEIGHTS, METHODOLOGY_LIMITATIONS_DOC
from apps.quality.services import run_quality_assessment_for_version


class QualityIssueSerializer(serializers.ModelSerializer):
    class Meta:
        model = QualityIssue
        fields = [
            "id",
            "column_name",
            "issue_type",
            "severity",
            "affected_rows_count",
            "affected_percentage",
            "sample_row_indices",
            "sample_values",
            "rule_name",
            "description",
            "recommended_action",
            "created_at",
        ]


class QualityAssessmentSerializer(serializers.ModelSerializer):
    issues = QualityIssueSerializer(many=True, read_only=True)
    dataset_name = serializers.CharField(source="dataset_version.dataset.name", read_only=True)
    version_number = serializers.IntegerField(source="dataset_version.version_number", read_only=True)

    class Meta:
        model = QualityAssessment
        fields = [
            "id",
            "dataset_version",
            "dataset_name",
            "version_number",
            "completeness_score",
            "uniqueness_score",
            "validity_score",
            "consistency_score",
            "accuracy_validation_score",
            "overall_dq_score",
            "weights_used",
            "ge_validation_summary",
            "custom_rules_applied",
            "total_issues_count",
            "invalid_records_count",
            "scoring_methodology_notes",
            "issues",
            "created_at",
        ]


class RunQualityAssessmentInputSerializer(serializers.Serializer):
    weights = serializers.DictField(required=False)
    custom_rules = serializers.ListField(child=serializers.DictField(), required=False, default=list)

    def validate_weights(self, value):
        if value:
            return validate_dq_weights_dict(value)
        return value


class QualityAssessmentView(APIView):
    """Retrieve latest or execute a new Quality Assessment on a DatasetVersion."""

    permission_classes = [permissions.IsAuthenticated]

    def _get_version(self, request, version_id):
        version = get_object_or_404(
            DatasetVersion.objects.select_related("dataset", "dataset__owner"),
            pk=version_id,
        )
        if not IsOwnerOrAdmin().has_object_permission(request, self, version):
            return None
        return version

    def get(self, request, version_id):
        version = self._get_version(request, version_id)
        if version is None:
            return Response({"detail": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)
        assessment = (
            QualityAssessment.objects.prefetch_related("issues")
            .filter(dataset_version=version)
            .first()
        )
        if assessment is None:
            assessment = run_quality_assessment_for_version(version, user=request.user)
        return Response(QualityAssessmentSerializer(assessment).data)

    def post(self, request, version_id):
        version = self._get_version(request, version_id)
        if version is None:
            return Response({"detail": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)

        input_ser = RunQualityAssessmentInputSerializer(data=request.data)
        input_ser.is_valid(raise_exception=True)

        assessment = run_quality_assessment_for_version(
            version,
            user=request.user,
            weights=input_ser.validated_data.get("weights"),
            custom_rules=input_ser.validated_data.get("custom_rules"),
        )
        log_audit_event(
            user=request.user,
            action="quality.assess",
            resource_type="QualityAssessment",
            resource_id=assessment.id,
            details={
                "version_id": str(version.id),
                "overall_dq_score": assessment.overall_dq_score,
                "total_issues": assessment.total_issues_count,
            },
            request=request,
        )
        return Response(QualityAssessmentSerializer(assessment).data, status=status.HTTP_201_CREATED)


class ScoringFormulaInfoView(APIView):
    """Expose configurable DQ scoring formula specification and limitations."""

    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        return Response(
            {
                "formula": "DQ Score = w_C * C + w_U * U + w_V * V + w_S * S + w_A * A",
                "default_weights": DEFAULT_WEIGHTS,
                "user_weights": getattr(request.user, "default_dq_weights", DEFAULT_WEIGHTS),
                "score_range": [0, 100],
                "methodology_and_limitations": METHODOLOGY_LIMITATIONS_DOC,
            }
        )
