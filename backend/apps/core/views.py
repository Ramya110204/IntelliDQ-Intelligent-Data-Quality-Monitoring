"""Core views: health check and audit logs."""

from django.db import connection
from django.utils import timezone
from rest_framework import generics, permissions, serializers, status
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.core.models import AuditLog


class AuditLogSerializer(serializers.ModelSerializer):
    username = serializers.CharField(source="user.username", read_only=True, default=None)

    class Meta:
        model = AuditLog
        fields = [
            "id",
            "username",
            "action",
            "resource_type",
            "resource_id",
            "details",
            "ip_address",
            "created_at",
        ]


class HealthCheckView(APIView):
    """System health check endpoint verifying API and database readiness."""

    permission_classes = [permissions.AllowAny]
    authentication_classes = []

    def get(self, request):
        db_ok = True
        db_error = None
        try:
            with connection.cursor() as cursor:
                cursor.execute("SELECT 1")
                cursor.fetchone()
        except Exception as exc:
            db_ok = False
            db_error = str(exc)

        payload = {
            "status": "healthy" if db_ok else "degraded",
            "service": "IntelliDQ Backend",
            "database": "connected" if db_ok else f"error: {db_error}",
            "timestamp": timezone.now().isoformat(),
        }
        return Response(
            payload,
            status=status.HTTP_200_OK if db_ok else status.HTTP_503_SERVICE_UNAVAILABLE,
        )


class AuditLogListView(generics.ListAPIView):
    """List audit events for the authenticated user (or all events for admins)."""

    serializer_class = AuditLogSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self):
        user = self.request.user
        if getattr(user, "role", None) == "admin" or user.is_superuser:
            return AuditLog.objects.select_related("user").all()
        return AuditLog.objects.select_related("user").filter(user=user)
