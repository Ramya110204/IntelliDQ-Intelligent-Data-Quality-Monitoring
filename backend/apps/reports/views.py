"""Serializers, views, and URLs for Report Generation."""

import os
from django.http import FileResponse
from django.shortcuts import get_object_or_404
from rest_framework import generics, permissions, serializers, status
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.core.audit import log_audit_event
from apps.core.permissions import IsOwnerOrAdmin
from apps.datasets.models import DatasetVersion
from apps.drift.models import DriftResult
from apps.reports.models import Report
from apps.reports.services import generate_and_save_report


class ReportSerializer(serializers.ModelSerializer):
    dataset_name = serializers.CharField(source="dataset.name", read_only=True, default=None)
    generated_by_username = serializers.CharField(
        source="generated_by.username", read_only=True, default=None
    )

    class Meta:
        model = Report
        fields = [
            "id",
            "dataset",
            "dataset_name",
            "dataset_version",
            "drift_result",
            "report_type",
            "report_format",
            "title",
            "summary_metadata",
            "generated_by_username",
            "created_at",
        ]


class ReportGenerateSerializer(serializers.Serializer):
    report_type = serializers.ChoiceField(choices=Report.ReportType.choices)
    report_format = serializers.ChoiceField(choices=Report.ReportFormat.choices)
    dataset_version_id = serializers.UUIDField(required=False, allow_null=True)
    compare_version_id = serializers.UUIDField(required=False, allow_null=True)
    drift_result_id = serializers.UUIDField(required=False, allow_null=True)


class ReportListGenerateView(APIView):
    """List generated reports or generate a new PDF/Excel/CSV report."""

    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        user = request.user
        qs = Report.objects.select_related("dataset", "generated_by")
        if not (getattr(user, "role", None) == "admin" or user.is_superuser):
            qs = qs.filter(generated_by=user)
        return Response(ReportSerializer(qs[:50], many=True).data)

    def post(self, request):
        inp = ReportGenerateSerializer(data=request.data)
        inp.is_valid(raise_exception=True)

        perm = IsOwnerOrAdmin()
        version = None
        compare_ver = None
        drift_res = None

        if inp.validated_data.get("dataset_version_id"):
            version = get_object_or_404(
                DatasetVersion.objects.select_related("dataset__owner"),
                pk=inp.validated_data["dataset_version_id"],
            )
            if not perm.has_object_permission(request, self, version):
                return Response({"detail": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)

        if inp.validated_data.get("compare_version_id"):
            compare_ver = get_object_or_404(
                DatasetVersion.objects.select_related("dataset__owner"),
                pk=inp.validated_data["compare_version_id"],
            )
            if not perm.has_object_permission(request, self, compare_ver):
                return Response({"detail": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)

        if inp.validated_data.get("drift_result_id"):
            drift_res = get_object_or_404(
                DriftResult.objects.select_related("reference_version__dataset__owner"),
                pk=inp.validated_data["drift_result_id"],
            )
            if not perm.has_object_permission(request, self, drift_res):
                return Response({"detail": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)

        report = generate_and_save_report(
            report_type=inp.validated_data["report_type"],
            report_format=inp.validated_data["report_format"],
            user=request.user,
            version=version,
            compare_version=compare_ver,
            drift_result=drift_res,
        )
        log_audit_event(
            user=request.user,
            action="report.generate",
            resource_type="Report",
            resource_id=report.id,
            details={"report_type": report.report_type, "format": report.report_format},
            request=request,
        )
        return Response(ReportSerializer(report).data, status=status.HTTP_201_CREATED)


class ReportDownloadView(APIView):
    """Download a generated report file securely."""

    permission_classes = [permissions.IsAuthenticated]

    def get(self, request, report_id):
        report = get_object_or_404(
            Report.objects.select_related("dataset__owner", "generated_by"),
            pk=report_id,
        )
        if not IsOwnerOrAdmin().has_object_permission(request, self, report):
            return Response({"detail": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)

        mime_map = {
            "pdf": "application/pdf",
            "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            "csv": "text/csv; charset=utf-8",
        }
        filename = os.path.basename(report.file.name)
        response = FileResponse(
            report.file.open("rb"),
            content_type=mime_map.get(report.report_format, "application/octet-stream"),
        )
        response["Content-Disposition"] = f'attachment; filename="{filename}"'
        return response


class ReportDeleteView(generics.DestroyAPIView):
    permission_classes = [permissions.IsAuthenticated, IsOwnerOrAdmin]
    queryset = Report.objects.select_related("dataset__owner", "generated_by")

    def perform_destroy(self, instance):
        if instance.file:
            instance.file.delete(save=False)
        instance.delete()
