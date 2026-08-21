"""Patient serializers for the staff API."""

from __future__ import annotations

from rest_framework import serializers

from apps.patients.constants import AccessDeliveryChannel, Gender, PatientStatus
from apps.patients.models import AccessChallenge, Patient, PatientAccess, PatientNote


class PatientListSerializer(serializers.ModelSerializer):
    full_name = serializers.CharField(read_only=True)
    open_assignment_count = serializers.IntegerField(read_only=True, default=0)
    last_submission_at = serializers.DateTimeField(read_only=True, allow_null=True)
    next_due_at = serializers.DateTimeField(read_only=True, allow_null=True)
    has_portal_access = serializers.SerializerMethodField()

    class Meta:
        model = Patient
        fields = (
            "id",
            "patient_number",
            "first_name",
            "last_name",
            "full_name",
            "date_of_birth",
            "gender",
            "phone",
            "email",
            "status",
            "open_assignment_count",
            "last_submission_at",
            "next_due_at",
            "has_portal_access",
            "created_at",
        )

    def get_has_portal_access(self, patient: Patient) -> bool:
        return bool(getattr(patient, "usable_access_count", 0))


class PatientSerializer(serializers.ModelSerializer):
    full_name = serializers.CharField(read_only=True)

    class Meta:
        model = Patient
        fields = (
            "id",
            "patient_number",
            "first_name",
            "last_name",
            "full_name",
            "date_of_birth",
            "gender",
            "phone",
            "email",
            "address",
            "emergency_contact_name",
            "emergency_contact_phone",
            "status",
            "notes",
            "created_at",
            "updated_at",
            "archived_at",
        )
        read_only_fields = ("id", "created_at", "updated_at", "archived_at", "full_name")

    def validate_patient_number(self, value: str) -> str:
        return value.strip()

    def validate(self, attrs: dict) -> dict:
        instance = self.instance
        email = attrs.get("email", getattr(instance, "email", ""))
        phone = attrs.get("phone", getattr(instance, "phone", ""))
        if not email and not phone:
            raise serializers.ValidationError(
                {
                    "email": [
                        "Provide an email address or a phone number so the patient can be "
                        "sent their forms."
                    ]
                }
            )
        return attrs


class PatientCreateSerializer(PatientSerializer):
    patient_number = serializers.CharField(required=False, allow_blank=True, max_length=32)
    status = serializers.ChoiceField(
        choices=PatientStatus.choices, default=PatientStatus.ACTIVE, required=False
    )
    gender = serializers.ChoiceField(
        choices=Gender.choices, default=Gender.UNDISCLOSED, required=False, allow_blank=True
    )


class PatientAccessSerializer(serializers.ModelSerializer):
    masked_destination = serializers.CharField(read_only=True)
    is_usable = serializers.BooleanField(read_only=True)
    created_by_name = serializers.SerializerMethodField()

    class Meta:
        model = PatientAccess
        fields = (
            "id",
            "label",
            "delivery_channel",
            "masked_destination",
            "expires_at",
            "revoked_at",
            "last_used_at",
            "use_count",
            "is_usable",
            "created_at",
            "created_by_name",
        )

    def get_created_by_name(self, access: PatientAccess) -> str:
        return access.created_by.full_name if access.created_by else "System"


class PatientAccessCreateSerializer(serializers.Serializer):
    delivery_channel = serializers.ChoiceField(
        choices=AccessDeliveryChannel.choices, required=False
    )
    label = serializers.CharField(max_length=120, required=False, allow_blank=True, default="")
    ttl_days = serializers.IntegerField(min_value=1, max_value=365, required=False)
    send_invitation = serializers.BooleanField(default=True)


class PatientNoteSerializer(serializers.ModelSerializer):
    author_name = serializers.SerializerMethodField()

    class Meta:
        model = PatientNote
        fields = ("id", "body", "author_name", "created_at")
        read_only_fields = ("id", "author_name", "created_at")

    def get_author_name(self, note: PatientNote) -> str:
        return note.author.full_name if note.author else "Unknown"


class AccessChallengeSerializer(serializers.ModelSerializer):
    """Returned to the patient portal after a code has been sent."""

    debug_code = serializers.SerializerMethodField()

    class Meta:
        model = AccessChallenge
        fields = ("id", "channel", "destination_hint", "expires_at", "debug_code")

    def get_debug_code(self, challenge: AccessChallenge) -> str | None:
        return getattr(challenge, "debug_code", None)


class PatientProfileSerializer(serializers.ModelSerializer):
    """What a patient may see and change about themselves in the portal."""

    full_name = serializers.CharField(read_only=True)
    organization_name = serializers.SerializerMethodField()

    class Meta:
        model = Patient
        fields = (
            "id",
            "patient_number",
            "first_name",
            "last_name",
            "full_name",
            "date_of_birth",
            "phone",
            "email",
            "address",
            "emergency_contact_name",
            "emergency_contact_phone",
            "organization_name",
        )
        read_only_fields = (
            "id",
            "patient_number",
            "first_name",
            "last_name",
            "full_name",
            "date_of_birth",
            "organization_name",
        )

    def get_organization_name(self, patient: Patient) -> str:
        return patient.organization.name


class AccessVerifySerializer(serializers.Serializer):
    """Step 1 from an invitation link."""

    token = serializers.CharField(max_length=200, trim_whitespace=True)


class AccessResumeSerializer(serializers.Serializer):
    """Step 1 from a reminder link."""

    reference = serializers.CharField(max_length=500, trim_whitespace=True)


class AccessConfirmSerializer(serializers.Serializer):
    """Step 2: the one-time code."""

    challenge_id = serializers.UUIDField()
    code = serializers.CharField(min_length=4, max_length=10, trim_whitespace=True)
