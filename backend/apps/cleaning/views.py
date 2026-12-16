"""Serializers, views, and URLs for Intelligent Data Cleaning."""

from django.shortcuts import get_object_or_404
from rest_framework import permissions, serializers, status
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.cleaning.models import CleaningOperation
from apps.cleaning.services import (
    apply_approved_cleaning_operations,
    generate_cleaning_recommendations,
    preview_cleaning_operations,
)
from apps.core.audit import log_audit_event
from apps.core.permissions import CanModifyDataset, IsOwnerOrAdmin
from apps.datasets.models import DatasetVersion
from apps.datasets.serializers import DatasetVersionSerializer


class CleaningOperationSerializer(serializers.ModelSerializer):
    source_version_number = serializers.IntegerField(
        source="source_version.version_number", read_only=True
    )
    target_version_number = serializers.IntegerField(
        source="target_version.version_number", read_only=True, default=None
    )
    approved_by_username = serializers.CharField(
        source="approved_by.username", read_only=True, default=None
    )

    class Meta:
        model = CleaningOperation
        fields = [
            "id",
            "dataset",
            "source_version",
            "source_version_number",
            "target_version",
            "target_version_number",
            "operation_type",
            "column_name",
            "parameters",
            "recommendation_reason",
            "estimated_rows_affected",
            "actual_rows_affected",
            "preview_diff",
            "status",
            "approved_by_username",
            "applied_at",
            "created_at",
        ]


class CleaningPreviewInputSerializer(serializers.Serializer):
    operation_ids = serializers.ListField(
        child=serializers.UUIDField(), required=False, default=list
    )
    custom_operations = serializers.ListField(
        child=serializers.DictField(), required=False, default=list
    )


class CleaningVersionView(APIView):
    """List cleaning history/operations for a dataset version or generate smart recommendations."""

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

        # Return operations where this version is source OR all history for its dataset
        scope = request.query_params.get("scope", "dataset")
        if scope == "version":
            qs = CleaningOperation.objects.select_related(
                "source_version", "target_version", "approved_by"
            ).filter(source_version=version)
        else:
            qs = CleaningOperation.objects.select_related(
                "source_version", "target_version", "approved_by"
            ).filter(dataset=version.dataset)

        return Response(CleaningOperationSerializer(qs, many=True).data)

    def post(self, request, version_id):
        if not CanModifyDataset().has_permission(request, self):
            return Response({"detail": "Read-only viewers cannot generate cleaning operations."}, status=status.HTTP_403_FORBIDDEN)
        version = self._get_version(request, version_id)
        if version is None:
            return Response({"detail": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)

        ops = generate_cleaning_recommendations(version, user=request.user)
        log_audit_event(
            user=request.user,
            action="cleaning.recommend",
            resource_type="DatasetVersion",
            resource_id=version.id,
            details={"recommendations_count": len(ops)},
            request=request,
        )
        return Response(CleaningOperationSerializer(ops, many=True).data, status=status.HTTP_201_CREATED)


class CleaningPreviewView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request, version_id):
        version = get_object_or_404(
            DatasetVersion.objects.select_related("dataset", "dataset__owner"),
            pk=version_id,
        )
        if not IsOwnerOrAdmin().has_object_permission(request, self, version):
            return Response({"detail": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)

        inp = CleaningPreviewInputSerializer(data=request.data)
        inp.is_valid(raise_exception=True)

        op_ids = inp.validated_data["operation_ids"]
        custom_ops = inp.validated_data["custom_operations"]

        ops_payload = []
        if op_ids:
            db_ops = CleaningOperation.objects.filter(id__in=op_ids, source_version=version)
            for o in db_ops:
                ops_payload.append(
                    {
                        "operation_type": o.operation_type,
                        "column_name": o.column_name,
                        "parameters": o.parameters,
                    }
                )
        ops_payload.extend(custom_ops)

        if not ops_payload:
            return Response(
                {"detail": "Provide at least one operation_id or custom_operation to preview."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        preview = preview_cleaning_operations(version, ops_payload, user=request.user)
        return Response(preview)


class CleaningOperationDecisionView(APIView):
    """Approve or reject a specific recommended cleaning operation."""

    permission_classes = [permissions.IsAuthenticated, CanModifyDataset]

    def post(self, request, operation_id, decision):
        op = get_object_or_404(
            CleaningOperation.objects.select_related("dataset__owner"),
            pk=operation_id,
        )
        if not IsOwnerOrAdmin().has_object_permission(request, self, op):
            return Response({"detail": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)
        if op.status == CleaningOperation.Status.APPLIED:
            return Response(
                {"detail": "Already applied operations cannot be modified."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        if decision == "approve":
            op.status = CleaningOperation.Status.APPROVED
            op.approved_by = request.user
        elif decision == "reject":
            op.status = CleaningOperation.Status.REJECTED
            op.approved_by = request.user
        else:
            return Response({"detail": "Invalid decision."}, status=status.HTTP_400_BAD_REQUEST)

        # Allow tweaking parameters on approval if provided
        if isinstance(request.data.get("parameters"), dict):
            op.parameters = request.data["parameters"]

        op.save()
        log_audit_event(
            user=request.user,
            action=f"cleaning.{decision}",
            resource_type="CleaningOperation",
            resource_id=op.id,
            details={"operation_type": op.operation_type, "column_name": op.column_name},
            request=request,
        )
        return Response(CleaningOperationSerializer(op).data)


class CleaningApplyView(APIView):
    """Apply approved or selected cleaning operations to produce a new DatasetVersion."""

    permission_classes = [permissions.IsAuthenticated, CanModifyDataset]

    def post(self, request, version_id):
        version = get_object_or_404(
            DatasetVersion.objects.select_related("dataset", "dataset__owner"),
            pk=version_id,
        )
        if not IsOwnerOrAdmin().has_object_permission(request, self, version):
            return Response({"detail": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)

        inp = CleaningPreviewInputSerializer(data=request.data)
        inp.is_valid(raise_exception=True)

        result = apply_approved_cleaning_operations(
            version,
            operation_ids=[str(x) for x in inp.validated_data["operation_ids"]],
            custom_operations=inp.validated_data["custom_operations"],
            user=request.user,
        )
        new_version = DatasetVersion.objects.get(pk=result["new_version_id"])
        log_audit_event(
            user=request.user,
            action="cleaning.apply",
            resource_type="DatasetVersion",
            resource_id=new_version.id,
            details=result,
            request=request,
        )
        return Response(
            {
                **result,
                "new_version": DatasetVersionSerializer(new_version).data,
            },
            status=status.HTTP_201_CREATED,
        )
