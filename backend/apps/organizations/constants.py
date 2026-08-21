"""Organization and membership enumerations plus the role capability matrix."""

from __future__ import annotations

from django.db import models


class OrganizationStatus(models.TextChoices):
    ACTIVE = "ACTIVE", "Active"
    SUSPENDED = "SUSPENDED", "Suspended"
    ARCHIVED = "ARCHIVED", "Archived"


class MembershipRole(models.TextChoices):
    OWNER = "OWNER", "Organization owner"
    ADMIN = "ADMIN", "Organization admin"
    STAFF = "STAFF", "Staff"
    REVIEWER = "REVIEWER", "Doctor / reviewer"


class MembershipStatus(models.TextChoices):
    ACTIVE = "ACTIVE", "Active"
    INVITED = "INVITED", "Invited"
    SUSPENDED = "SUSPENDED", "Suspended"


ALL_ROLES = (
    MembershipRole.OWNER,
    MembershipRole.ADMIN,
    MembershipRole.STAFF,
    MembershipRole.REVIEWER,
)

#: Roles that may change organization settings and manage members.
ORG_ADMIN_ROLES = (MembershipRole.OWNER, MembershipRole.ADMIN)

#: Roles that may manage patients, forms, assignments and schedules.
CLINICAL_OPS_ROLES = (MembershipRole.OWNER, MembershipRole.ADMIN, MembershipRole.STAFF)

#: Roles that may publish or archive a form template.
FORM_PUBLISH_ROLES = ORG_ADMIN_ROLES

#: Roles that may review, annotate and reopen submissions.
REVIEW_ROLES = ALL_ROLES

#: Roles that may read the audit trail.
AUDIT_ROLES = ORG_ADMIN_ROLES

#: Role ranking used to stop a member escalating past their own level.
ROLE_RANK = {
    MembershipRole.OWNER: 40,
    MembershipRole.ADMIN: 30,
    MembershipRole.STAFF: 20,
    MembershipRole.REVIEWER: 10,
}
