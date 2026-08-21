"""Read-only audit trail for owners and admins."""

from __future__ import annotations

from django_filters import rest_framework as filters
from drf_spectacular.utils import extend_schema
from rest_framework import mixins, viewsets

from apps.audit.constants import AuditAction
from apps.audit.models import AuditLog
from apps.audit.serializers import AuditLogSerializer
from apps.common.mixins import OrganizationScopedMixin
from apps.common.permissions import roles
from apps.organizations.constants import AUDIT_ROLES


class AuditLogFilter(filters.FilterSet):
    action = filters.MultipleChoiceFilter(choices=AuditAction.choices)
    resource_type = filters.CharFilter(field_name="resource_type", lookup_expr="iexact")
    resource_id = filters.CharFilter(field_name="resource_id")
    actor = filters.UUIDFilter(field_name="actor_user_id")
    after = filters.IsoDateTimeFilter(field_name="created_at", lookup_expr="gte")
    before = filters.IsoDateTimeFilter(field_name="created_at", lookup_expr="lte")

    class Meta:
        model = AuditLog
        fields = ["action", "actor_type", "resource_type", "resource_id"]


@extend_schema(tags=["audit"])
class AuditLogViewSet(OrganizationScopedMixin, mixins.ListModelMixin, viewsets.GenericViewSet):
    serializer_class = AuditLogSerializer
    permission_classes = [roles(*AUDIT_ROLES)]
    filterset_class = AuditLogFilter
    ordering = ["-created_at"]
    queryset = AuditLog.objects.all()

    def get_queryset(self):
        return super().get_queryset().select_related("actor_user").order_by("-created_at")
