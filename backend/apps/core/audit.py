"""Audit logging helper."""

from typing import Any, Optional
from apps.core.json_utils import sanitize_for_json
from apps.core.models import AuditLog


def get_client_ip(request) -> Optional[str]:
    if request is None:
        return None
    x_forwarded_for = request.META.get("HTTP_X_FORWARDED_FOR")
    if x_forwarded_for:
        return x_forwarded_for.split(",")[0].strip()
    return request.META.get("REMOTE_ADDR")


def log_audit_event(
    *,
    user=None,
    action: str,
    resource_type: str,
    resource_id: Any = "",
    details: Optional[dict] = None,
    request=None,
) -> AuditLog:
    """Persist an audit log record."""
    return AuditLog.objects.create(
        user=user if getattr(user, "is_authenticated", False) else None,
        action=action,
        resource_type=resource_type,
        resource_id=str(resource_id) if resource_id else "",
        details=sanitize_for_json(details or {}),
        ip_address=get_client_ip(request),
    )
