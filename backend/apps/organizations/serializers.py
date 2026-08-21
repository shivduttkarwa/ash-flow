"""Organization and membership serializers."""

from __future__ import annotations

import zoneinfo

from rest_framework import serializers

from apps.accounts.serializers import UserSerializer
from apps.organizations.constants import MembershipRole, MembershipStatus
from apps.organizations.models import Membership, Organization


class OrganizationSerializer(serializers.ModelSerializer):
    logo_url = serializers.SerializerMethodField()
    member_count = serializers.IntegerField(read_only=True)

    class Meta:
        model = Organization
        fields = (
            "id",
            "name",
            "slug",
            "email",
            "phone",
            "address",
            "timezone",
            "logo_url",
            "status",
            "member_count",
            "created_at",
            "updated_at",
        )
        read_only_fields = ("id", "slug", "status", "created_at", "updated_at")

    def get_logo_url(self, organization: Organization) -> str | None:
        return organization.logo.url if organization.logo else None

    def validate_timezone(self, value: str) -> str:
        if value not in zoneinfo.available_timezones():
            raise serializers.ValidationError("Choose a valid timezone.")
        return value

    def validate_name(self, value: str) -> str:
        if not value.strip():
            raise serializers.ValidationError("An organization name is required.")
        return value.strip()


class MembershipSerializer(serializers.ModelSerializer):
    user = UserSerializer(read_only=True)

    class Meta:
        model = Membership
        fields = (
            "id",
            "user",
            "role",
            "status",
            "title",
            "created_at",
            "updated_at",
        )
        read_only_fields = ("id", "user", "created_at", "updated_at")


class MembershipCreateSerializer(serializers.Serializer):
    email = serializers.EmailField()
    first_name = serializers.CharField(max_length=80)
    last_name = serializers.CharField(max_length=80)
    phone = serializers.CharField(max_length=32, required=False, allow_blank=True, default="")
    role = serializers.ChoiceField(choices=MembershipRole.choices)
    title = serializers.CharField(max_length=120, required=False, allow_blank=True, default="")


class MembershipUpdateSerializer(serializers.Serializer):
    role = serializers.ChoiceField(choices=MembershipRole.choices, required=False)
    status = serializers.ChoiceField(choices=MembershipStatus.choices, required=False)
    title = serializers.CharField(max_length=120, required=False, allow_blank=True)
