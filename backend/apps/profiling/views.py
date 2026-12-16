"""Serializers, views, and URLs for Automated Data Profiling."""

from django.shortcuts import get_object_or_404
from rest_framework import permissions, serializers, status
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.core.audit import log_audit_event
from apps.core.permissions import IsOwnerOrAdmin
from apps.datasets.models import DatasetVersion
from apps.profiling.models import ProfilingResult
from apps.profiling.services import run_profiling_for_version


class ProfilingResultSerializer(serializers.ModelSerializer):
    dataset_name = serializers.CharField(source="dataset_version.dataset.name", read_only=True)
    version_number = serializers.IntegerField(source="dataset_version.version_number", read_only=True)

    class Meta:
        model = ProfilingResult
        fields = [
            "id",
            "dataset_version",
            "dataset_name",
            "version_number",
            "row_count",
            "column_count",
            "duplicate_row_count",
            "missing_cells_count",
            "missing_cells_pct",
            "memory_usage_bytes",
            "column_profiles",
            "numerical_distributions",
            "categorical_distributions",
            "correlation_matrix",
            "execution_time_ms",
            "created_at",
            "updated_at",
        ]
        read_only_fields = fields


class ProfilingRunView(APIView):
    """Trigger or retrieve automated data profiling for a DatasetVersion."""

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
        result = ProfilingResult.objects.filter(dataset_version=version).first()
        if result is None:
            result = run_profiling_for_version(version)
        return Response(ProfilingResultSerializer(result).data)

    def post(self, request, version_id):
        version = self._get_version(request, version_id)
        if version is None:
            return Response({"detail": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)
        force = bool(request.data.get("force", True))
        result = run_profiling_for_version(version, force=force)
        log_audit_event(
            user=request.user,
            action="profiling.run",
            resource_type="DatasetVersion",
            resource_id=version.id,
            details={"row_count": result.row_count, "column_count": result.column_count},
            request=request,
        )
        return Response(ProfilingResultSerializer(result).data, status=status.HTTP_200_OK)
