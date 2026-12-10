from datetime import datetime, timedelta, timezone as dt_timezone
from django.utils import timezone as dj_timezone
from rest_framework.permissions import BasePermission

from .models import Role


class IsOwner(BasePermission):
    def has_permission(self, request, view):
        return bool(
            request.user
            and request.user.is_authenticated
            and request.user.is_active
            and request.user.role == Role.OWNER
        )


class IsManagerOrOwner(BasePermission):
    def has_permission(self, request, view):
        return bool(
            request.user
            and request.user.is_authenticated
            and request.user.is_active
            and request.user.role in [Role.OWNER, Role.MANAGER]
        )


class IsStaffRole(BasePermission):
    def has_permission(self, request, view):
        return bool(
            request.user
            and request.user.is_authenticated
            and request.user.is_active
            and request.user.role in [Role.OWNER, Role.MANAGER, Role.CASHIER]
        )


class RequireReLoginEvery4Days(BasePermission):
    """
    JWT token berilganidan  user ma'lumoti o'zgarganidan beri
    4 kundan oshgan bo'lsa, qayta kirishni talab qiladi.
    """

    def has_permission(self, request, view):
        if not request.user or not request.user.is_authenticated:
            return False

        now = dj_timezone.now()

        if hasattr(request, 'auth') and request.auth:
            payload = getattr(request.auth, 'payload', None)
            if isinstance(payload, dict) and 'iat' in payload:
                issued_at = datetime.fromtimestamp(payload['iat'], tz=dt_timezone.utc)
                if now - issued_at > timedelta(days=4):
                    return False

        if getattr(request.user, 'updated_at', None):
            if now - request.user.updated_at > timedelta(days=4):
                return False

        return True