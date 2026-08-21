"""Tenant root: an Organization is one clinic or hospital."""

from __future__ import annotations

import zoneinfo

from django.conf import settings
from django.core.validators import RegexValidator
from django.db import models

from apps.common.models import BaseModel
from apps.organizations.constants import (
    MembershipRole,
    MembershipStatus,
    OrganizationStatus,
)

SLUG_VALIDATOR = RegexValidator(
    r"^[a-z0-9]+(?:-[a-z0-9]+)*$",
    "Use lowercase letters, numbers and single hyphens.",
)


def timezone_choices() -> list[tuple[str, str]]:
    return [(name, name) for name in sorted(zoneinfo.available_timezones())]


class Organization(BaseModel):
    name = models.CharField(max_length=180)
    slug = models.SlugField(max_length=60, unique=True, validators=[SLUG_VALIDATOR])
    email = models.EmailField(blank=True)
    phone = models.CharField(max_length=32, blank=True)
    address = models.TextField(blank=True)
    timezone = models.CharField(
        max_length=64,
        default="UTC",
        help_text="IANA timezone. Due dates and schedules are evaluated in this zone.",
    )
    logo = models.FileField(upload_to="organization-logos/", blank=True)
    status = models.CharField(
        max_length=16, choices=OrganizationStatus.choices, default=OrganizationStatus.ACTIVE
    )

    class Meta:
        db_table = "organizations_organization"
        ordering = ["name"]
        indexes = [models.Index(fields=["status"], name="org_status_idx")]

    def __str__(self) -> str:
        return self.name

    def clean(self) -> None:
        super().clean()
        from django.core.exceptions import ValidationError

        if self.timezone not in zoneinfo.available_timezones():
            raise ValidationError({"timezone": "Unknown timezone."})

    @property
    def is_active(self) -> bool:
        return self.status == OrganizationStatus.ACTIVE


class MembershipQuerySet(models.QuerySet):
    def active(self) -> MembershipQuerySet:
        return self.filter(
            status=MembershipStatus.ACTIVE, organization__status=OrganizationStatus.ACTIVE
        )

    def with_role(self, *roles: str) -> MembershipQuerySet:
        return self.filter(role__in=roles)


class Membership(BaseModel):
    """Links a user to an organization with exactly one role."""

    organization = models.ForeignKey(
        Organization, on_delete=models.CASCADE, related_name="memberships"
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="memberships"
    )
    role = models.CharField(
        max_length=16, choices=MembershipRole.choices, default=MembershipRole.STAFF
    )
    status = models.CharField(
        max_length=16, choices=MembershipStatus.choices, default=MembershipStatus.ACTIVE
    )
    invited_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="invited_memberships",
    )
    title = models.CharField(max_length=120, blank=True, help_text="Job title shown to staff.")

    objects = MembershipQuerySet.as_manager()

    class Meta:
        db_table = "organizations_membership"
        ordering = ["user__first_name", "user__last_name"]
        constraints = [
            models.UniqueConstraint(
                fields=["organization", "user"], name="uniq_membership_per_org_user"
            )
        ]
        indexes = [
            models.Index(fields=["organization", "role"], name="membership_org_role_idx"),
            models.Index(fields=["organization", "status"], name="membership_org_status_idx"),
        ]

    def __str__(self) -> str:
        return f"{self.user_id} @ {self.organization_id} ({self.role})"

    @property
    def is_active(self) -> bool:
        return self.status == MembershipStatus.ACTIVE
