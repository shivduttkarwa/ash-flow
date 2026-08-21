"""Patients, their secure portal access, and staff notes."""

from __future__ import annotations

from django.conf import settings
from django.core.validators import RegexValidator
from django.db import models
from django.utils import timezone

from apps.common.models import BaseModel, OrganizationOwnedModel
from apps.common.utils import hash_token, mask_email, mask_phone
from apps.patients.constants import (
    AccessDeliveryChannel,
    Gender,
    PatientStatus,
)

PHONE_VALIDATOR = RegexValidator(r"^\+?[0-9 ()\-]{6,32}$", "Enter a valid phone number.")


class PatientQuerySet(models.QuerySet):
    def active(self) -> PatientQuerySet:
        return self.filter(status=PatientStatus.ACTIVE)

    def not_archived(self) -> PatientQuerySet:
        return self.exclude(status=PatientStatus.ARCHIVED)

    def search(self, term: str) -> PatientQuerySet:
        """Name / number / phone / email search.

        Uses PostgreSQL full text ranking when available and falls back to a portable
        ILIKE search elsewhere, so the same code path works in tests and in production.
        """
        term = (term or "").strip()
        if not term:
            return self

        from django.db import connections

        vendor = connections[self.db].vendor
        if vendor == "postgresql" and len(term) > 2:
            from django.contrib.postgres.search import SearchQuery, SearchVector

            vector = SearchVector("first_name", "last_name", "patient_number")
            return self.annotate(search=vector).filter(
                models.Q(search=SearchQuery(term, search_type="plain"))
                | models.Q(patient_number__icontains=term)
                | models.Q(phone__icontains=term)
                | models.Q(email__icontains=term)
            )

        return self.filter(
            models.Q(first_name__icontains=term)
            | models.Q(last_name__icontains=term)
            | models.Q(patient_number__icontains=term)
            | models.Q(phone__icontains=term)
            | models.Q(email__icontains=term)
        )


class Patient(OrganizationOwnedModel):
    patient_number = models.CharField(max_length=32, db_index=True)
    first_name = models.CharField(max_length=80)
    last_name = models.CharField(max_length=80)
    date_of_birth = models.DateField(null=True, blank=True)
    gender = models.CharField(
        max_length=16, choices=Gender.choices, default=Gender.UNDISCLOSED, blank=True
    )
    phone = models.CharField(max_length=32, blank=True, validators=[PHONE_VALIDATOR])
    email = models.EmailField(blank=True)
    address = models.TextField(blank=True)
    emergency_contact_name = models.CharField(max_length=160, blank=True)
    emergency_contact_phone = models.CharField(
        max_length=32, blank=True, validators=[PHONE_VALIDATOR]
    )
    status = models.CharField(
        max_length=16, choices=PatientStatus.choices, default=PatientStatus.ACTIVE, db_index=True
    )
    notes = models.TextField(blank=True, help_text="Short internal summary. Not shown to patients.")
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="created_patients",
    )
    archived_at = models.DateTimeField(null=True, blank=True)

    objects = PatientQuerySet.as_manager()

    class Meta:
        db_table = "patients_patient"
        ordering = ["last_name", "first_name"]
        constraints = [
            models.UniqueConstraint(
                fields=["organization", "patient_number"], name="uniq_patient_number_per_org"
            )
        ]
        indexes = [
            models.Index(fields=["organization", "status"], name="patient_org_status_idx"),
            models.Index(fields=["organization", "last_name"], name="patient_org_lastname_idx"),
            models.Index(fields=["organization", "email"], name="patient_org_email_idx"),
        ]

    def __str__(self) -> str:
        return f"{self.patient_number} {self.full_name}"

    @property
    def full_name(self) -> str:
        return f"{self.first_name} {self.last_name}".strip()

    @property
    def is_active(self) -> bool:
        return self.status == PatientStatus.ACTIVE

    def archive(self) -> None:
        self.status = PatientStatus.ARCHIVED
        self.archived_at = timezone.now()
        self.save(update_fields=["status", "archived_at", "updated_at"])

    def restore(self) -> None:
        self.status = PatientStatus.ACTIVE
        self.archived_at = None
        self.save(update_fields=["status", "archived_at", "updated_at"])


class PatientAccessQuerySet(models.QuerySet):
    def usable(self) -> PatientAccessQuerySet:
        return self.filter(revoked_at__isnull=True, expires_at__gt=timezone.now())


class PatientAccess(OrganizationOwnedModel):
    """A secure, revocable portal credential for one patient.

    Only the SHA-256 hash of the token is stored: a database dump cannot be replayed to
    impersonate a patient. The raw token is shown once, at creation, and is delivered to
    the patient over their chosen channel.
    """

    patient = models.ForeignKey(Patient, on_delete=models.CASCADE, related_name="access_grants")
    token_hash = models.CharField(max_length=64, unique=True, db_index=True)
    label = models.CharField(max_length=120, blank=True)
    delivery_channel = models.CharField(
        max_length=8, choices=AccessDeliveryChannel.choices, default=AccessDeliveryChannel.EMAIL
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="issued_patient_access",
    )
    expires_at = models.DateTimeField(db_index=True)
    revoked_at = models.DateTimeField(null=True, blank=True)
    revoked_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="revoked_patient_access",
    )
    last_used_at = models.DateTimeField(null=True, blank=True)
    use_count = models.PositiveIntegerField(default=0)

    objects = PatientAccessQuerySet.as_manager()

    class Meta:
        db_table = "patients_patient_access"
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["patient", "-created_at"], name="access_patient_created_idx"),
        ]

    def __str__(self) -> str:
        return f"access for {self.patient_id}"

    @classmethod
    def find_by_raw_token(cls, raw_token: str) -> PatientAccess | None:
        if not raw_token:
            return None
        return (
            cls.objects.select_related("patient", "organization")
            .filter(token_hash=hash_token(raw_token))
            .first()
        )

    @property
    def is_revoked(self) -> bool:
        return self.revoked_at is not None

    @property
    def is_expired(self) -> bool:
        return self.expires_at <= timezone.now()

    @property
    def is_usable(self) -> bool:
        return not self.is_revoked and not self.is_expired and self.patient.is_active

    def revoke(self, by=None) -> None:
        if self.revoked_at is None:
            self.revoked_at = timezone.now()
            self.revoked_by = by
            self.save(update_fields=["revoked_at", "revoked_by", "updated_at"])

    def touch(self) -> None:
        self.last_used_at = timezone.now()
        self.use_count += 1
        self.save(update_fields=["last_used_at", "use_count", "updated_at"])

    @property
    def masked_destination(self) -> str:
        if self.delivery_channel == AccessDeliveryChannel.SMS:
            return mask_phone(self.patient.phone)
        return mask_email(self.patient.email)


class AccessChallenge(BaseModel):
    """A one-time code proving the person holding the link is the patient."""

    access = models.ForeignKey(PatientAccess, on_delete=models.CASCADE, related_name="challenges")
    code_hash = models.CharField(max_length=64)
    channel = models.CharField(max_length=8, choices=AccessDeliveryChannel.choices)
    destination_hint = models.CharField(max_length=120, blank=True)
    expires_at = models.DateTimeField()
    attempts = models.PositiveSmallIntegerField(default=0)
    consumed_at = models.DateTimeField(null=True, blank=True)
    ip_address = models.GenericIPAddressField(null=True, blank=True)

    class Meta:
        db_table = "patients_access_challenge"
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["access", "-created_at"], name="challenge_access_idx")]

    def __str__(self) -> str:
        return f"challenge {self.id}"

    @property
    def is_open(self) -> bool:
        return self.consumed_at is None and self.expires_at > timezone.now()

    def consume(self) -> None:
        self.consumed_at = timezone.now()
        self.save(update_fields=["consumed_at", "updated_at"])


class PatientNote(OrganizationOwnedModel):
    """Free-text clinical note recorded by staff against a patient."""

    patient = models.ForeignKey(Patient, on_delete=models.CASCADE, related_name="clinical_notes")
    author = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        related_name="patient_notes",
    )
    body = models.TextField()

    class Meta:
        db_table = "patients_patient_note"
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["patient", "-created_at"], name="note_patient_idx")]

    def __str__(self) -> str:
        return f"note on {self.patient_id}"
