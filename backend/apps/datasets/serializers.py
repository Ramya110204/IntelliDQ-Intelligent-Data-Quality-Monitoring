"""Serializers for Dataset and DatasetVersion."""

from rest_framework import serializers
from apps.datasets.models import Dataset, DatasetVersion


class DatasetVersionSerializer(serializers.ModelSerializer):
    created_by_username = serializers.CharField(
        source="created_by.username", read_only=True, default=None
    )
    latest_dq_score = serializers.SerializerMethodField()

    class Meta:
        model = DatasetVersion
        fields = [
            "id",
            "dataset",
            "version_number",
            "file_size_bytes",
            "file_hash_sha256",
            "mime_type",
            "row_count",
            "column_count",
            "columns_metadata",
            "is_original",
            "source_version",
            "notes",
            "created_by_username",
            "latest_dq_score",
            "created_at",
            "updated_at",
        ]
        read_only_fields = fields

    def get_latest_dq_score(self, obj):
        latest = obj.quality_assessments.order_by("-created_at").first()
        return latest.overall_dq_score if latest else None


class DatasetSerializer(serializers.ModelSerializer):
    owner_username = serializers.CharField(source="owner.username", read_only=True)
    versions_count = serializers.IntegerField(source="versions.count", read_only=True)
    latest_version = serializers.SerializerMethodField()

    class Meta:
        model = Dataset
        fields = [
            "id",
            "owner",
            "owner_username",
            "name",
            "description",
            "original_filename",
            "file_format",
            "current_version_number",
            "is_archived",
            "versions_count",
            "latest_version",
            "created_at",
            "updated_at",
        ]
        read_only_fields = [
            "id",
            "owner",
            "owner_username",
            "original_filename",
            "file_format",
            "current_version_number",
            "versions_count",
            "latest_version",
            "created_at",
            "updated_at",
        ]

    def get_latest_version(self, obj):
        latest = obj.versions.order_by("-version_number").first()
        if not latest:
            return None
        return DatasetVersionSerializer(latest).data


class DatasetUploadSerializer(serializers.Serializer):
    file = serializers.FileField()
    name = serializers.CharField(max_length=200, required=False, allow_blank=True)
    description = serializers.CharField(required=False, allow_blank=True, default="")
    notes = serializers.CharField(required=False, allow_blank=True, default="")
