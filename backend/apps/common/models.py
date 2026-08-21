"""Abstract base models shared by every domain app."""

from __future__ import annotations

import uuid

from django.db import models


class UUIDPrimaryKeyModel(models.Model):
    """UUID primary keys keep ids non-enumerable in URLs and safe to merge across tenants."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)

    class Meta:
        abstract = True


class TimeStampedModel(models.Model):
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        abstract = True


class BaseModel(UUIDPrimaryKeyModel, TimeStampedModel):
    class Meta:
        abstract = True


class OrganizationOwnedQuerySet(models.QuerySet):
    def for_organization(self, organization) -> OrganizationOwnedQuerySet:
        """Every tenant scoped read must go through here."""
        return self.filter(organization=organization)


class OrganizationOwnedModel(BaseModel):
    """Anything a clinic owns. `organization` is always required and always indexed."""

    organization = models.ForeignKey(
        "organizations.Organization",
        on_delete=models.CASCADE,
        related_name="%(class)ss",
        db_index=True,
    )

    objects = OrganizationOwnedQuerySet.as_manager()

    class Meta:
        abstract = True
