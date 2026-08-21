"""Organization and membership operations, plus the capability matrix.

`capabilities_for` is the single source of truth for what a role may do. The backend
enforces it through permission classes; the same dictionary is sent to the browser purely
so the UI can hide controls the user could not use anyway.
"""

from __future__ import annotations

from typing import Any

from django.db import transaction

from apps.audit.constants import AuditAction
from apps.audit.services import record as record_audit
from apps.common.exceptions import ConflictError, FormValidationError
from apps.common.utils import generate_token, unique_slug
from apps.organizations.constants import (
    AUDIT_ROLES,
    CLINICAL_OPS_ROLES,
    FORM_PUBLISH_ROLES,
    ORG_ADMIN_ROLES,
    REVIEW_ROLES,
    ROLE_RANK,
    MembershipRole,
    MembershipStatus,
)
from apps.organizations.models import Membership, Organization

CAPABILITIES = (
    ("manage_organization", ORG_ADMIN_ROLES),
    ("manage_members", ORG_ADMIN_ROLES),
    ("manage_patients", CLINICAL_OPS_ROLES),
    ("view_patients", MembershipRole.values),
    ("manage_forms", CLINICAL_OPS_ROLES),
    ("publish_forms", FORM_PUBLISH_ROLES),
    ("manage_assignments", CLINICAL_OPS_ROLES),
    ("manage_schedules", CLINICAL_OPS_ROLES),
    ("review_submissions", REVIEW_ROLES),
    ("view_reports", MembershipRole.values),
    ("view_audit_log", AUDIT_ROLES),
)


def capabilities_for(role: str | None) -> dict[str, bool]:
    if role is None:
        return {name: False for name, _ in CAPABILITIES}
    return {name: role in allowed for name, allowed in CAPABILITIES}


@transaction.atomic
def create_organization(*, name: str, owner, timezone_name: str = "UTC", **extra) -> Organization:
    """Create a clinic and make `owner` its first member."""
    organization = Organization.objects.create(
        name=name.strip(),
        slug=unique_slug(Organization, name),
        timezone=timezone_name,
        **extra,
    )
    Membership.objects.create(
        organization=organization,
        user=owner,
        role=MembershipRole.OWNER,
        status=MembershipStatus.ACTIVE,
    )
    return organization


@transaction.atomic
def invite_member(
    *,
    organization,
    email: str,
    first_name: str,
    last_name: str,
    role: str,
    invited_by,
    title: str = "",
    phone: str = "",
    request=None,
) -> tuple[Membership, str | None]:
    """Add a staff member, creating their user account if this is their first organization.

    Returns (membership, password_setup_token). The token is None when the person already
    had an account, because their existing password still works.
    """
    from django.contrib.auth import get_user_model

    from apps.accounts.models import PasswordResetToken

    User = get_user_model()
    email = email.strip().lower()

    actor_membership = Membership.objects.filter(organization=organization, user=invited_by).first()
    if actor_membership and ROLE_RANK[role] > ROLE_RANK[actor_membership.role]:
        raise FormValidationError(
            "You cannot grant a role higher than your own.",
            fields={"role": ["Not permitted."]},
        )

    user = User.objects.filter(email=email).first()
    setup_token: str | None = None
    if user is None:
        user = User.objects.create_user(
            email=email,
            password=None,
            first_name=first_name.strip(),
            last_name=last_name.strip(),
            phone=phone.strip(),
        )
        user.set_unusable_password()
        user.save(update_fields=["password"])
        setup_token = generate_token()
        PasswordResetToken.issue(user, setup_token, ttl_seconds=7 * 24 * 3600)

    if Membership.objects.filter(organization=organization, user=user).exists():
        raise ConflictError("That person is already a member of this organization.")

    membership = Membership.objects.create(
        organization=organization,
        user=user,
        role=role,
        status=MembershipStatus.ACTIVE,
        invited_by=invited_by,
        title=title[:120],
    )

    record_audit(
        action=AuditAction.MEMBER_INVITED,
        organization=organization,
        request=request,
        actor_user=invited_by,
        resource=membership,
        metadata={"role": role, "new_account": setup_token is not None},
    )
    return membership, setup_token


def update_member(
    *, membership: Membership, actor_membership: Membership, data: dict[str, Any], request=None
) -> Membership:
    """Change a member's role, title or status, respecting role ranking."""
    target_role = data.get("role", membership.role)
    if ROLE_RANK[target_role] > ROLE_RANK[actor_membership.role]:
        raise FormValidationError(
            "You cannot grant a role higher than your own.",
            fields={"role": ["Not permitted."]},
        )
    if membership.role == MembershipRole.OWNER and actor_membership.role != MembershipRole.OWNER:
        raise FormValidationError(
            "Only an owner can change another owner.", fields={"role": ["Not permitted."]}
        )
    if membership.id == actor_membership.id and target_role != membership.role:
        raise FormValidationError(
            "You cannot change your own role.", fields={"role": ["Not permitted."]}
        )
    if membership.role == MembershipRole.OWNER and target_role != MembershipRole.OWNER:
        _assert_not_last_owner(membership)

    changed: list[str] = []
    for field in ("role", "title", "status"):
        if field in data and getattr(membership, field) != data[field]:
            setattr(membership, field, data[field])
            changed.append(field)
    if changed:
        membership.save(update_fields=[*changed, "updated_at"])
        record_audit(
            action=AuditAction.MEMBER_UPDATED,
            organization=membership.organization,
            request=request,
            actor_user=actor_membership.user,
            resource=membership,
            metadata={"fields": changed, "role": membership.role},
        )
    return membership


def remove_member(*, membership: Membership, actor_membership: Membership, request=None) -> None:
    if membership.id == actor_membership.id:
        raise ConflictError("You cannot remove yourself from the organization.")
    if membership.role == MembershipRole.OWNER and actor_membership.role != MembershipRole.OWNER:
        raise ConflictError("Only an owner can remove another owner.")
    if membership.role == MembershipRole.OWNER:
        _assert_not_last_owner(membership)

    record_audit(
        action=AuditAction.MEMBER_REMOVED,
        organization=membership.organization,
        request=request,
        actor_user=actor_membership.user,
        resource=membership,
        metadata={"role": membership.role, "user_id": str(membership.user_id)},
    )
    membership.delete()


def _assert_not_last_owner(membership: Membership) -> None:
    remaining = (
        Membership.objects.filter(
            organization=membership.organization,
            role=MembershipRole.OWNER,
            status=MembershipStatus.ACTIVE,
        )
        .exclude(id=membership.id)
        .count()
    )
    if remaining == 0:
        raise ConflictError("An organization must always have at least one owner.")
