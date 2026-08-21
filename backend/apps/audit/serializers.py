"""Audit log serializers."""

from __future__ import annotations

from rest_framework import serializers

from apps.audit.models import AuditLog


class AuditLogSerializer(serializers.ModelSerializer):
    actor_name = serializers.SerializerMethodField()

    class Meta:
        model = AuditLog
        fields = (
            "id",
            "action",
            "actor_type",
            "actor_name",
            "resource_type",
            "resource_id",
            "metadata",
            "ip_address",
            "request_id",
            "created_at",
        )
        read_only_fields = fields

    def get_actor_name(self, entry: AuditLog) -> str:
        return entry.actor_label or "System"
