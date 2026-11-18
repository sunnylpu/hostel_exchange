from rest_framework import permissions
from apps.accounts.models import UserRole

class IsStudent(permissions.BasePermission):
    """Allows access only to authenticated student residents."""
    def has_permission(self, request, view):
        return bool(request.user and request.user.is_authenticated and request.user.role == UserRole.STUDENT)

class IsHostelWarden(permissions.BasePermission):
    """Allows access only to assigned hostel wardens or chief wardens."""
    def has_permission(self, request, view):
        return bool(
            request.user and request.user.is_authenticated and 
            request.user.role in [UserRole.HOSTEL_WARDEN, UserRole.CHIEF_WARDEN]
        )

class IsChiefWarden(permissions.BasePermission):
    """Allows access only to Chief Warden."""
    def has_permission(self, request, view):
        return bool(request.user and request.user.is_authenticated and request.user.role == UserRole.CHIEF_WARDEN)

class IsHostelAdmin(permissions.BasePermission):
    """Allows access to hostel administrative office staff."""
    def has_permission(self, request, view):
        return bool(
            request.user and request.user.is_authenticated and 
            (request.user.role == UserRole.HOSTEL_ADMIN or request.user.is_staff)
        )

class IsDeanOrAdmin(permissions.BasePermission):
    """Allows access to executive leadership or admin for reporting."""
    def has_permission(self, request, view):
        return bool(
            request.user and request.user.is_authenticated and 
            request.user.role in [UserRole.DEAN_SW, UserRole.HOSTEL_ADMIN, UserRole.CHIEF_WARDEN]
        )
