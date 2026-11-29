from rest_framework.permissions import BasePermission
from apps.iam.models import Role


class HasRole(BasePermission):
    """Subclass or configure `allowed_roles` on the view."""

    def has_permission(self, request, view) -> bool:
        user = request.user
        if not user or not user.is_authenticated:
            return False
        if user.role == Role.PLATFORM_SUPERADMIN:
            return True
        allowed_roles = getattr(view, "allowed_roles", None)
        if not allowed_roles:
            return True
        return user.role in allowed_roles


class IsTenantMember(BasePermission):
    """Ensures staff users only access resources belonging to their hospital."""

    def has_object_permission(self, request, view, obj) -> bool:
        user = request.user
        if user.role in (Role.PLATFORM_SUPERADMIN, Role.PATIENT):
            return True
        obj_hospital_id = getattr(obj, "hospital_id", None)
        return obj_hospital_id is not None and obj_hospital_id == user.hospital_id
