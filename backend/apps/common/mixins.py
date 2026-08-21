"""Reusable view mixins.

`OrganizationScopedMixin` is the single place tenant filtering is applied for staff
endpoints. Every staff viewset that touches organization-owned data uses it, so a missing
filter is a visible omission rather than a silent leak.
"""

from __future__ import annotations

from django.db.models import QuerySet
from rest_framework.exceptions import PermissionDenied

from apps.common.permissions import resolve_membership


class OrganizationScopedMixin:
    """Filters every queryset by the caller's active organization."""

    organization_field = "organization"

    @property
    def organization(self):
        membership = resolve_membership(self.request)
        if membership is None:
            raise PermissionDenied("You are not a member of an active organization.")
        return membership.organization

    @property
    def membership(self):
        return resolve_membership(self.request)

    def get_queryset(self) -> QuerySet:
        queryset = super().get_queryset()
        return queryset.filter(**{self.organization_field: self.organization})

    def perform_create(self, serializer) -> None:
        serializer.save(organization=self.organization)

    def get_serializer_context(self) -> dict:
        context = super().get_serializer_context()
        context["organization"] = self.organization
        context["membership"] = self.membership
        return context
