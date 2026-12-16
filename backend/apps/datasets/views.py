"""Views for dataset upload, management, versioning, preview, and download."""

import math
import os
from django.db import transaction
from django.http import HttpResponse
from django.shortcuts import get_object_or_404
from rest_framework import generics, permissions, status
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.core.audit import log_audit_event
from apps.core.json_utils import sanitize_for_json
from apps.core.permissions import CanModifyDataset, IsOwnerOrAdmin
from apps.datasets.loader import (
    dataframe_to_bytes,
    extract_columns_metadata,
    load_version_dataframe,
)
from apps.datasets.models import Dataset, DatasetVersion
from apps.datasets.serializers import (
    DatasetSerializer,
    DatasetUploadSerializer,
    DatasetVersionSerializer,
)
from apps.datasets.validators import compute_sha256, validate_uploaded_dataset_file


def get_accessible_datasets(user):
    if getattr(user, "role", None) == "admin" or user.is_superuser:
        return Dataset.objects.select_related("owner").prefetch_related("versions").all()
    return Dataset.objects.select_related("owner").prefetch_related("versions").filter(owner=user)


class DatasetListView(generics.ListAPIView):
    serializer_class = DatasetSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self):
        qs = get_accessible_datasets(self.request.user)
        search = self.request.query_params.get("search", "").strip()
        archived = self.request.query_params.get("archived")
        fmt = self.request.query_params.get("format", "").strip().lower()
        if search:
            qs = qs.filter(name__icontains=search)
        if archived in {"true", "false"}:
            qs = qs.filter(is_archived=(archived == "true"))
        if fmt in {"csv", "xlsx"}:
            qs = qs.filter(file_format=fmt)
        return qs


class DatasetUploadView(APIView):
    permission_classes = [permissions.IsAuthenticated, CanModifyDataset]
    parser_classes = [MultiPartParser, FormParser]

    def post(self, request):
        serializer = DatasetUploadSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        uploaded_file = serializer.validated_data["file"]

        file_format, mime_type, df = validate_uploaded_dataset_file(uploaded_file)
        file_hash = compute_sha256(uploaded_file)
        orig_name = os.path.basename(uploaded_file.name)
        dataset_name = (
            serializer.validated_data.get("name", "").strip()
            or os.path.splitext(orig_name)[0]
        )

        with transaction.atomic():
            dataset = Dataset.objects.create(
                owner=request.user,
                name=dataset_name,
                description=serializer.validated_data.get("description", ""),
                original_filename=orig_name,
                file_format=file_format,
                current_version_number=1,
            )
            version = DatasetVersion.objects.create(
                dataset=dataset,
                version_number=1,
                file=uploaded_file,
                file_size_bytes=uploaded_file.size,
                file_hash_sha256=file_hash,
                mime_type=mime_type,
                row_count=len(df),
                column_count=len(df.columns),
                columns_metadata=sanitize_for_json(extract_columns_metadata(df)),
                is_original=True,
                notes=serializer.validated_data.get("notes", "Initial original upload"),
                created_by=request.user,
            )

        log_audit_event(
            user=request.user,
            action="dataset.upload",
            resource_type="Dataset",
            resource_id=dataset.id,
            details={
                "filename": orig_name,
                "format": file_format,
                "rows": version.row_count,
                "columns": version.column_count,
                "version_id": str(version.id),
            },
            request=request,
        )

        return Response(
            {
                "dataset": DatasetSerializer(dataset).data,
                "version": DatasetVersionSerializer(version).data,
            },
            status=status.HTTP_201_CREATED,
        )


class DatasetDetailView(generics.RetrieveUpdateDestroyAPIView):
    serializer_class = DatasetSerializer
    permission_classes = [permissions.IsAuthenticated, CanModifyDataset, IsOwnerOrAdmin]

    def get_queryset(self):
        return get_accessible_datasets(self.request.user)

    def perform_destroy(self, instance):
        dataset_id = str(instance.id)
        dataset_name = instance.name
        # Remove stored version files from disk safely
        for version in instance.versions.all():
            if version.file:
                version.file.delete(save=False)
        instance.delete()
        log_audit_event(
            user=self.request.user,
            action="dataset.delete",
            resource_type="Dataset",
            resource_id=dataset_id,
            details={"name": dataset_name},
            request=self.request,
        )


class DatasetVersionListView(generics.ListAPIView):
    serializer_class = DatasetVersionSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self):
        dataset = get_object_or_404(
            get_accessible_datasets(self.request.user),
            pk=self.kwargs["pk"],
        )
        return dataset.versions.select_related("created_by").all()


class DatasetNewVersionUploadView(APIView):
    """Upload a new batch/version for an existing dataset (useful for drift monitoring)."""

    permission_classes = [permissions.IsAuthenticated, CanModifyDataset]
    parser_classes = [MultiPartParser, FormParser]

    def post(self, request, pk):
        dataset = get_object_or_404(get_accessible_datasets(request.user), pk=pk)
        if not IsOwnerOrAdmin().has_object_permission(request, self, dataset):
            return Response({"detail": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)

        serializer = DatasetUploadSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        uploaded_file = serializer.validated_data["file"]

        file_format, mime_type, df = validate_uploaded_dataset_file(uploaded_file)
        file_hash = compute_sha256(uploaded_file)

        with transaction.atomic():
            dataset = Dataset.objects.select_for_update().get(pk=dataset.pk)
            next_version = dataset.current_version_number + 1
            version = DatasetVersion.objects.create(
                dataset=dataset,
                version_number=next_version,
                file=uploaded_file,
                file_size_bytes=uploaded_file.size,
                file_hash_sha256=file_hash,
                mime_type=mime_type,
                row_count=len(df),
                column_count=len(df.columns),
                columns_metadata=sanitize_for_json(extract_columns_metadata(df)),
                is_original=True,
                notes=serializer.validated_data.get("notes", f"Uploaded batch v{next_version} ({file_format})"),
                created_by=request.user,
            )
            dataset.current_version_number = next_version
            dataset.save(update_fields=["current_version_number", "updated_at"])

        log_audit_event(
            user=request.user,
            action="dataset.new_version_upload",
            resource_type="DatasetVersion",
            resource_id=version.id,
            details={"dataset_id": str(dataset.id), "version_number": next_version},
            request=request,
        )
        return Response(DatasetVersionSerializer(version).data, status=status.HTTP_201_CREATED)


class DatasetVersionPreviewView(APIView):
    """Paginated preview of dataset rows with optional text search."""

    permission_classes = [permissions.IsAuthenticated]

    def get(self, request, version_id):
        version = get_object_or_404(
            DatasetVersion.objects.select_related("dataset", "dataset__owner"),
            pk=version_id,
        )
        if not IsOwnerOrAdmin().has_object_permission(request, self, version):
            return Response({"detail": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)

        df = load_version_dataframe(version)
        search = request.query_params.get("search", "").strip().lower()
        if search:
            mask = df.apply(
                lambda row: any(search in str(val).lower() for val in row.values),
                axis=1,
            )
            df = df[mask]

        try:
            page = max(1, int(request.query_params.get("page", 1)))
        except ValueError:
            page = 1
        try:
            page_size = min(200, max(1, int(request.query_params.get("page_size", 50))))
        except ValueError:
            page_size = 50

        total_rows = len(df)
        total_pages = max(1, math.ceil(total_rows / page_size))
        page = min(page, total_pages)
        start = (page - 1) * page_size
        end = start + page_size

        slice_df = df.iloc[start:end].copy()
        slice_df.insert(0, "__row_index__", slice_df.index.tolist())
        records = sanitize_for_json(slice_df.to_dict(orient="records"))

        return Response(
            {
                "version": DatasetVersionSerializer(version).data,
                "columns": [str(c) for c in df.columns],
                "rows": records,
                "total_rows": total_rows,
                "page": page,
                "page_size": page_size,
                "total_pages": total_pages,
            }
        )


class DatasetVersionDownloadView(APIView):
    """Authenticated download of a dataset version in CSV or XLSX format."""

    permission_classes = [permissions.IsAuthenticated]

    def get(self, request, version_id):
        version = get_object_or_404(
            DatasetVersion.objects.select_related("dataset", "dataset__owner"),
            pk=version_id,
        )
        if not IsOwnerOrAdmin().has_object_permission(request, self, version):
            return Response({"detail": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)

        export_fmt = request.query_params.get("format", version.dataset.file_format).lower()
        if export_fmt not in {"csv", "xlsx"}:
            export_fmt = "csv"

        df = load_version_dataframe(version)
        payload = dataframe_to_bytes(df, export_fmt)
        base_name = os.path.splitext(version.dataset.original_filename)[0]
        kind = "original" if version.is_original else "cleaned"
        download_name = f"{base_name}_v{version.version_number}_{kind}.{export_fmt}"

        content_type = (
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
            if export_fmt == "xlsx"
            else "text/csv; charset=utf-8"
        )
        response = HttpResponse(payload, content_type=content_type)
        response["Content-Disposition"] = f'attachment; filename="{download_name}"'
        return response
