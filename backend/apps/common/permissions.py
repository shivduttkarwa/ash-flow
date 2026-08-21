"""Role based access control.

Tenant resolution happens here and nowhere else. The organization is always derived from
the authenticated user's memberships; a client supplied organization id is only ever used
to *select between* memberships the user already has, never to grant access.
"""

from __future__ import annotations

from rest_framework import permissions
from rest_framework.exceptions import NotAuthenticated, PermissionDenied

ORGANIZATION_HEADER = "HTTP_X_ORGANIZATION"


class RolePermission(permissions.BasePermission):
    """Base class: resolves the active membership and checks the role allow-list.

    Subclasses set `allowed_roles` (all roles when empty) and optionally
    `read_only_roles`, which may perform safe methods but not writes.
    """

    allowed_roles: tuple[str, ...] = ()
    read_only_roles: tuple[str, ...] = ()
    message = "You do not have permission to perform this action."

    def has_permission(self, request, view) -> bool:
        membership = resolve_membership(request)
        if membership is None:
            raise PermissionDenied("You are not a member of an active organization.")

        if not self.allowed_roles:
            return True
        role = membership.role
        if role in self.allowed_roles:
            return True
        return request.method in permissions.SAFE_METHODS and role in self.read_only_roles


def resolve_membership(request):
    """Attach `organization` and `membership` to the request, or return None."""
    from apps.organizations.constants import MembershipStatus, OrganizationStatus
    from apps.organizations.models import Membership

    user = getattr(request, "user", None)
    if user is None or not getattr(user, "is_authenticated", False):
        raise NotAuthenticated("Authentication is required.")

    cached = getattr(request, "membership", None)
    if cached is not None:
        return cached

    memberships = list(
        Membership.objects.select_related("organization")
        .filter(
            user=user,
            status=MembershipStatus.ACTIVE,
            organization__status=OrganizationStatus.ACTIVE,
        )
        .order_by("created_at")
    )
    if not memberships:
        return None

    requested = request.META.get(ORGANIZATION_HEADER, "").strip()
    membership = memberships[0]
    if requested:
        match = next((m for m in memberships if str(m.organization_id) == requested), None)
        if match is None:
            # The header named an organization this user is not a member of.
            raise PermissionDenied("You do not have access to that organization.")
        membership = match

    _attach(request, membership)
    return membership


def _attach(request, membership) -> None:
    request.membership = membership
    request.organization = membership.organization
    underlying = getattr(request, "_request", None)
    if underlying is not None:
        underlying.membership = membership
        underlying.organization = membership.organization


def roles(*allowed: str, read_only: tuple[str, ...] = ()) -> type[RolePermission]:
    """Build a permission class for a set of roles.

    Usage::

        permission_classes = [roles(MembershipRole.OWNER, MembershipRole.ADMIN)]
    """

    return type(
        "RolePermissionGenerated",
        (RolePermission,),
        {"allowed_roles": tuple(allowed), "read_only_roles": tuple(read_only)},
    )


class IsOrganizationMember(RolePermission):
    """Any active member of an active organization."""


class IsPatientSession(permissions.BasePermission):
    """Authenticated patient portal session (never a staff user)."""

    message = "A patient session is required."

    def has_permission(self, request, view) -> bool:
        patient = getattr(request, "patient", None)
        return patient is not None and patient.is_active


class IsSuperUser(permissions.BasePermission):
    def has_permission(self, request, view) -> bool:
        user = getattr(request, "user", None)
        return bool(user and user.is_authenticated and user.is_superuser)
