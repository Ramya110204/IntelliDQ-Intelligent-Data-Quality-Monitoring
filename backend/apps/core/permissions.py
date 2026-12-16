"""Role-based and object-ownership permissions for IntelliDQ."""

from rest_framework import permissions


class IsOwnerOrAdmin(permissions.BasePermission):
    """Allow access only to the resource owner or an admin user."""

    def has_object_permission(self, request, view, obj) -> bool:
        user = request.user
        if not user or not user.is_authenticated:
            return False
        if getattr(user, "role", None) == "admin" or user.is_superuser:
            return True

        owner = getattr(obj, "owner", None)
        if owner is not None:
            return owner == user
        dataset = getattr(obj, "dataset", None)
        if dataset is not None:
            return dataset.owner == user
        version = getattr(obj, "dataset_version", None)
        if version is not None:
            return version.dataset.owner == user
        ref_version = getattr(obj, "reference_version", None)
        if ref_version is not None:
            return ref_version.dataset.owner == user
        generated_by = getattr(obj, "generated_by", None)
        if generated_by is not None:
            return generated_by == user
        return False


class CanModifyDataset(permissions.BasePermission):
    """Viewers have read-only access; analysts and admins can create/modify."""

    def has_permission(self, request, view) -> bool:
        user = request.user
        if not user or not user.is_authenticated:
            return False
        if request.method in permissions.SAFE_METHODS:
            return True
        return getattr(user, "role", "analyst") in {"admin", "analyst"} or user.is_superuser
