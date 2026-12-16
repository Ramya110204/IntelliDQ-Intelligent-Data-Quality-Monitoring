"""Serializers, views, and URLs for Data Drift Monitoring."""

from django.db.models import Q
from django.shortcuts import get_object_or_404
from rest_framework import generics, permissions, serializers, status
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.core.audit import log_audit_event
from apps.core.permissions import IsOwnerOrAdmin
from apps.datasets.models import DatasetVersion
from apps.drift.models import DriftResult
from apps.drift.services import run_drift_analysis


class DriftResultSerializer(serializers.ModelSerializer):
    reference_label = serializers.SerializerMethodField()
    target_label = serializers.SerializerMethodField()

    class Meta:
        model = DriftResult
        fields = [
            "id",
            "reference_version",
            "target_version",
            "reference_label",
            "target_label",
            "overall_drift_status",
            "drifted_columns_count",
            "total_compared_columns",
            "column_drift_details",
            "missing_rate_comparison",
            "alerts",
            "psi_threshold_used",
            "created_at",
        ]

    def get_reference_label(self, obj):
        return f"{obj.reference_version.dataset.name} v{obj.reference_version.version_number}"

    def get_target_label(self, obj):
        return f"{obj.target_version.dataset.name} v{obj.target_version.version_number}"


class DriftCompareInputSerializer(serializers.Serializer):
    reference_version_id = serializers.UUIDField()
    target_version_id = serializers.UUIDField()
    psi_threshold = serializers.FloatField(required=False, min_value=0.05, max_value=1.0)


class DriftListAndCompareView(APIView):
    """List user's drift analyses or run a new drift comparison."""

    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        user = request.user
        qs = DriftResult.objects.select_related(
            "reference_version__dataset", "target_version__dataset"
        )
        if not (getattr(user, "role", None) == "admin" or user.is_superuser):
            qs = qs.filter(
                Q(reference_version__dataset__owner=user)
                | Q(target_version__dataset__owner=user)
            )
        return Response(DriftResultSerializer(qs[:30], many=True).data)

    def post(self, request):
        inp = DriftCompareInputSerializer(data=request.data)
        inp.is_valid(raise_exception=True)

        ref_ver = get_object_or_404(
            DatasetVersion.objects.select_related("dataset", "dataset__owner"),
            pk=inp.validated_data["reference_version_id"],
        )
        tar_ver = get_object_or_404(
            DatasetVersion.objects.select_related("dataset", "dataset__owner"),
            pk=inp.validated_data["target_version_id"],
        )
        perm = IsOwnerOrAdmin()
        if not (
            perm.has_object_permission(request, self, ref_ver)
            and perm.has_object_permission(request, self, tar_ver)
        ):
            return Response({"detail": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)

        threshold = inp.validated_data.get(
            "psi_threshold", getattr(request.user, "drift_psi_threshold", 0.25)
        )
        drift_result = run_drift_analysis(
            ref_ver,
            tar_ver,
            user=request.user,
            psi_threshold=threshold,
        )
        log_audit_event(
            user=request.user,
            action="drift.compare",
            resource_type="DriftResult",
            resource_id=drift_result.id,
            details={
                "reference_version_id": str(ref_ver.id),
                "target_version_id": str(tar_ver.id),
                "status": drift_result.overall_drift_status,
                "drifted_columns_count": drift_result.drifted_columns_count,
            },
            request=request,
        )
        return Response(DriftResultSerializer(drift_result).data, status=status.HTTP_201_CREATED)


class DriftDetailView(generics.RetrieveAPIView):
    serializer_class = DriftResultSerializer
    permission_classes = [permissions.IsAuthenticated, IsOwnerOrAdmin]
    queryset = DriftResult.objects.select_related(
        "reference_version__dataset__owner", "target_version__dataset__owner"
    )
