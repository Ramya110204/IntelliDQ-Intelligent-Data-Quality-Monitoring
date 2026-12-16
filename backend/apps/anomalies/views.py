"""Serializers, views, and URLs for ML Anomaly Detection."""

from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import permissions, serializers, status
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.anomalies.models import AnomalyResult
from apps.anomalies.services import run_anomaly_detection_for_version
from apps.core.audit import log_audit_event
from apps.core.permissions import CanModifyDataset, IsOwnerOrAdmin
from apps.datasets.models import DatasetVersion


class AnomalyResultSerializer(serializers.ModelSerializer):
    reviewed_by_username = serializers.CharField(
        source="reviewed_by.username", read_only=True, default=None
    )

    class Meta:
        model = AnomalyResult
        fields = [
            "id",
            "dataset_version",
            "run_id",
            "row_index",
            "record_snapshot",
            "isolation_forest_score",
            "lof_score",
            "iqr_flagged",
            "zscore_flagged",
            "composite_anomaly_score",
            "methods_flagged",
            "affected_columns",
            "explanation",
            "review_status",
            "reviewer_notes",
            "reviewed_by_username",
            "reviewed_at",
            "created_at",
        ]
        read_only_fields = [
            "id",
            "dataset_version",
            "run_id",
            "row_index",
            "record_snapshot",
            "isolation_forest_score",
            "lof_score",
            "iqr_flagged",
            "zscore_flagged",
            "composite_anomaly_score",
            "methods_flagged",
            "affected_columns",
            "explanation",
            "reviewed_by_username",
            "reviewed_at",
            "created_at",
        ]


class RunAnomalyInputSerializer(serializers.Serializer):
    contamination = serializers.FloatField(required=False, min_value=0.005, max_value=0.45)
    z_threshold = serializers.FloatField(required=False, min_value=1.5, max_value=6.0, default=3.0)
    iqr_multiplier = serializers.FloatField(required=False, min_value=1.0, max_value=4.0, default=1.5)


class AnomalyReviewSerializer(serializers.Serializer):
    review_status = serializers.ChoiceField(choices=AnomalyResult.ReviewStatus.choices)
    reviewer_notes = serializers.CharField(required=False, allow_blank=True, default="")


class AnomalyVersionView(APIView):
    """List detected anomalies or run ML anomaly detection on a DatasetVersion."""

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

        all_qs = list(
            AnomalyResult.objects.select_related("reviewed_by").filter(dataset_version=version)
        )
        status_filter = request.query_params.get("review_status")
        filtered_items = (
            [a for a in all_qs if a.review_status == status_filter]
            if status_filter
            else all_qs
        )

        method_counts = {
            "isolation_forest": sum(1 for a in all_qs if "Isolation Forest" in (a.methods_flagged or [])),
            "local_outlier_factor": sum(1 for a in all_qs if "Local Outlier Factor" in (a.methods_flagged or [])),
            "iqr": sum(1 for a in all_qs if a.iqr_flagged),
            "zscore": sum(1 for a in all_qs if a.zscore_flagged),
        }
        status_counts = {
            "pending": sum(1 for a in all_qs if a.review_status == "pending"),
            "confirmed": sum(1 for a in all_qs if a.review_status == "confirmed"),
            "dismissed": sum(1 for a in all_qs if a.review_status == "dismissed"),
            "false_positive": sum(1 for a in all_qs if a.review_status == "false_positive"),
        }
        return Response(
            {
                "total_anomalies": len(all_qs),
                "filtered_count": len(filtered_items),
                "method_counts": method_counts,
                "status_counts": status_counts,
                "results": AnomalyResultSerializer(filtered_items[:500], many=True).data,
            }
        )

    def post(self, request, version_id):
        version = self._get_version(request, version_id)
        if version is None:
            return Response({"detail": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)

        inp = RunAnomalyInputSerializer(data=request.data)
        inp.is_valid(raise_exception=True)
        contamination = inp.validated_data.get(
            "contamination", getattr(request.user, "anomaly_contamination", 0.05)
        )
        summary = run_anomaly_detection_for_version(
            version,
            contamination=contamination,
            z_threshold=inp.validated_data.get("z_threshold", 3.0),
            iqr_multiplier=inp.validated_data.get("iqr_multiplier", 1.5),
        )
        log_audit_event(
            user=request.user,
            action="anomalies.detect",
            resource_type="DatasetVersion",
            resource_id=version.id,
            details=summary,
            request=request,
        )
        qs = AnomalyResult.objects.select_related("reviewed_by").filter(dataset_version=version)[:500]
        return Response(
            {
                "summary": summary,
                "results": AnomalyResultSerializer(qs, many=True).data,
            },
            status=status.HTTP_200_OK,
        )


class AnomalyReviewView(APIView):
    """Allow analysts/admins to review an anomaly without deleting data."""

    permission_classes = [permissions.IsAuthenticated, CanModifyDataset]

    def patch(self, request, anomaly_id):
        anomaly = get_object_or_404(
            AnomalyResult.objects.select_related("dataset_version__dataset__owner"),
            pk=anomaly_id,
        )
        if not IsOwnerOrAdmin().has_object_permission(request, self, anomaly.dataset_version):
            return Response({"detail": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)

        ser = AnomalyReviewSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        anomaly.review_status = ser.validated_data["review_status"]
        anomaly.reviewer_notes = ser.validated_data.get("reviewer_notes", "")
        anomaly.reviewed_by = request.user
        anomaly.reviewed_at = timezone.now()
        anomaly.save(update_fields=["review_status", "reviewer_notes", "reviewed_by", "reviewed_at", "updated_at"])

        log_audit_event(
            user=request.user,
            action="anomalies.review",
            resource_type="AnomalyResult",
            resource_id=anomaly.id,
            details={"review_status": anomaly.review_status, "row_index": anomaly.row_index},
            request=request,
        )
        return Response(AnomalyResultSerializer(anomaly).data)
