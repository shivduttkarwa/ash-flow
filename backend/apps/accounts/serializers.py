"""Serializers for authentication and the signed-in user's own profile."""

from __future__ import annotations

from django.contrib.auth import authenticate, get_user_model
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework import serializers

User = get_user_model()


class UserSerializer(serializers.ModelSerializer):
    full_name = serializers.CharField(read_only=True)

    class Meta:
        model = User
        fields = (
            "id",
            "email",
            "first_name",
            "last_name",
            "full_name",
            "phone",
            "is_active",
            "last_login",
            "created_at",
            "updated_at",
        )
        read_only_fields = ("id", "email", "is_active", "last_login", "created_at", "updated_at")


class ProfileUpdateSerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = ("first_name", "last_name", "phone")

    def validate_first_name(self, value: str) -> str:
        if not value.strip():
            raise serializers.ValidationError("Your first name is required.")
        return value.strip()

    def validate_last_name(self, value: str) -> str:
        if not value.strip():
            raise serializers.ValidationError("Your last name is required.")
        return value.strip()


class LoginSerializer(serializers.Serializer):
    email = serializers.EmailField()
    password = serializers.CharField(write_only=True, trim_whitespace=False)

    def validate(self, attrs: dict) -> dict:
        user = authenticate(
            request=self.context.get("request"),
            username=attrs["email"].strip().lower(),
            password=attrs["password"],
        )
        if user is None:
            # Deliberately identical for unknown email and wrong password.
            raise serializers.ValidationError(
                {"non_field_errors": ["That email address and password do not match."]}
            )
        if not user.is_active:
            raise serializers.ValidationError(
                {"non_field_errors": ["This account has been deactivated."]}
            )
        attrs["user"] = user
        return attrs


class ChangePasswordSerializer(serializers.Serializer):
    current_password = serializers.CharField(write_only=True, trim_whitespace=False)
    new_password = serializers.CharField(write_only=True, trim_whitespace=False)

    def validate_current_password(self, value: str) -> str:
        user = self.context["request"].user
        if not user.check_password(value):
            raise serializers.ValidationError("Your current password is not correct.")
        return value

    def validate_new_password(self, value: str) -> str:
        user = self.context["request"].user
        try:
            validate_password(value, user)
        except DjangoValidationError as exc:
            raise serializers.ValidationError(list(exc.messages)) from exc
        return value


class PasswordResetRequestSerializer(serializers.Serializer):
    email = serializers.EmailField()


class PasswordResetConfirmSerializer(serializers.Serializer):
    token = serializers.CharField(write_only=True)
    new_password = serializers.CharField(write_only=True, trim_whitespace=False)

    def validate_new_password(self, value: str) -> str:
        try:
            validate_password(value)
        except DjangoValidationError as exc:
            raise serializers.ValidationError(list(exc.messages)) from exc
        return value


class MembershipSummarySerializer(serializers.Serializer):
    id = serializers.UUIDField()
    role = serializers.CharField()
    status = serializers.CharField()
    organization = serializers.SerializerMethodField()

    def get_organization(self, membership) -> dict:
        organization = membership.organization
        return {
            "id": str(organization.id),
            "name": organization.name,
            "slug": organization.slug,
            "timezone": organization.timezone,
            "status": organization.status,
            "logo_url": organization.logo.url if organization.logo else None,
        }


class SessionSerializer(serializers.Serializer):
    """Everything the SPA needs immediately after sign-in."""

    user = UserSerializer()
    memberships = MembershipSummarySerializer(many=True)
    active_organization_id = serializers.UUIDField(allow_null=True)
    role = serializers.CharField(allow_null=True)
    capabilities = serializers.DictField(child=serializers.BooleanField())
