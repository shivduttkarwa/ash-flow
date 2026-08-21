"""Patient lifecycle and secure portal access."""

from __future__ import annotations

import re
from datetime import timedelta
from typing import Any

from django.conf import settings
from django.core import signing
from django.db import IntegrityError, transaction
from django.db.models import Max
from django.utils import timezone

from apps.audit.constants import AuditAction
from apps.audit.services import record as record_audit
from apps.common.exceptions import ApplicationError, ConflictError, RateLimited
from apps.common.utils import (
    client_ip,
    generate_otp,
    generate_token,
    hash_token,
    in_days,
    in_seconds,
    tokens_equal,
)
from apps.notifications.constants import NotificationChannel, NotificationType
from apps.notifications.services import notify
from apps.patients.constants import AccessDeliveryChannel, PatientStatus
from apps.patients.models import AccessChallenge, Patient, PatientAccess

PATIENT_SESSION_SALT = "ashflow.patient.session"
ACCESS_REFERENCE_SALT = "ashflow.patient.access-reference"
PATIENT_NUMBER_RE = re.compile(r"(\d+)")
DEFAULT_NUMBER_PREFIX = "P-"


class PatientAccessError(ApplicationError):
    default_code = "PATIENT_ACCESS_INVALID"
    default_detail = "This link is no longer valid. Please ask the clinic for a new one."
    status_code = 401


def next_patient_number(organization) -> str:
    """Sequential, human friendly, unique within the organization."""
    latest = (
        Patient.objects.filter(
            organization=organization, patient_number__startswith=DEFAULT_NUMBER_PREFIX
        )
        .aggregate(Max("patient_number"))
        .get("patient_number__max")
    )
    highest = 0
    if latest:
        match = PATIENT_NUMBER_RE.search(latest)
        if match:
            highest = int(match.group(1))
    if highest == 0:
        highest = Patient.objects.filter(organization=organization).count()
    return f"{DEFAULT_NUMBER_PREFIX}{highest + 1:05d}"


def create_patient(*, organization, data: dict[str, Any], created_by=None, request=None) -> Patient:
    """Create a patient, allocating a patient number when one was not supplied."""
    payload = dict(data)
    supplied_number = (payload.pop("patient_number", "") or "").strip()

    for attempt in range(5):
        number = supplied_number or next_patient_number(organization)
        try:
            with transaction.atomic():
                patient = Patient.objects.create(
                    organization=organization,
                    patient_number=number,
                    created_by=created_by,
                    **payload,
                )
        except IntegrityError:
            if supplied_number:
                raise ConflictError(
                    "That patient number is already in use in this organization."
                ) from None
            if attempt == 4:
                raise
            continue
        record_audit(
            action=AuditAction.PATIENT_CREATED,
            organization=organization,
            request=request,
            actor_user=created_by,
            resource=patient,
            metadata={"patient_number": patient.patient_number},
        )
        return patient
    raise ConflictError("Could not allocate a patient number. Please try again.")


def archive_patient(*, patient: Patient, user=None, request=None) -> Patient:
    """Archive rather than delete, and close anything still open for that patient."""
    from apps.assignments.constants import OPEN_ASSIGNMENT_STATUSES, AssignmentStatus
    from apps.assignments.models import FormAssignment

    with transaction.atomic():
        patient.archive()
        FormAssignment.objects.filter(patient=patient, status__in=OPEN_ASSIGNMENT_STATUSES).update(
            status=AssignmentStatus.CANCELLED,
            cancelled_at=timezone.now(),
            cancellation_reason="Patient archived",
            updated_at=timezone.now(),
        )
        PatientAccess.objects.filter(patient=patient, revoked_at__isnull=True).update(
            revoked_at=timezone.now(), updated_at=timezone.now()
        )

    record_audit(
        action=AuditAction.PATIENT_ARCHIVED,
        organization=patient.organization,
        request=request,
        actor_user=user,
        resource=patient,
    )
    return patient


def restore_patient(*, patient: Patient, user=None, request=None) -> Patient:
    patient.restore()
    record_audit(
        action=AuditAction.PATIENT_RESTORED,
        organization=patient.organization,
        request=request,
        actor_user=user,
        resource=patient,
    )
    return patient


# ---------------------------------------------------------------------------------------
# Secure access
# ---------------------------------------------------------------------------------------


def create_access(
    *,
    patient: Patient,
    created_by=None,
    channel: str | None = None,
    label: str = "",
    ttl_days: int | None = None,
    send_invitation: bool = True,
    request=None,
) -> tuple[PatientAccess, str]:
    """Issue a new portal credential. Returns (access, raw_token) — the token is shown once."""
    if patient.status != PatientStatus.ACTIVE:
        raise ConflictError("Access can only be issued to an active patient.")

    channel = channel or (
        AccessDeliveryChannel.EMAIL if patient.email else AccessDeliveryChannel.SMS
    )
    if channel == AccessDeliveryChannel.EMAIL and not patient.email:
        raise ConflictError("This patient has no email address on record.")
    if channel == AccessDeliveryChannel.SMS and not patient.phone:
        raise ConflictError("This patient has no phone number on record.")

    raw_token = generate_token()
    access = PatientAccess.objects.create(
        organization=patient.organization,
        patient=patient,
        token_hash=hash_token(raw_token),
        label=label[:120],
        delivery_channel=channel,
        created_by=created_by,
        expires_at=in_days(ttl_days or settings.PATIENT_ACCESS_TOKEN_TTL_DAYS),
    )

    record_audit(
        action=AuditAction.PATIENT_ACCESS_CREATED,
        organization=patient.organization,
        request=request,
        actor_user=created_by,
        resource=access,
        metadata={"patient_id": str(patient.id), "channel": channel},
    )

    if send_invitation:
        notify(
            organization=patient.organization,
            notification_type=NotificationType.ACCESS_INVITATION,
            patient=patient,
            channels=(
                (NotificationChannel.SMS,)
                if channel == AccessDeliveryChannel.SMS
                else (NotificationChannel.EMAIL,)
            ),
            context={
                "patient_name": patient.first_name,
                "organization_name": patient.organization.name,
                "action_url": build_access_url(raw_token),
                "patient_id": str(patient.id),
            },
        )

    return access, raw_token


def build_access_url(raw_token: str) -> str:
    """First-time invitation link. Carries the one and only copy of the raw token."""
    return f"{settings.FRONTEND_BASE_URL}/portal/access/{raw_token}"


def access_reference(access: PatientAccess) -> str:
    """Signed pointer to an access grant used in reminder links.

    This is deliberately *not* a credential: it identifies which grant to challenge, and
    the patient still has to pass the one-time code. That is what lets reminders link
    straight to the portal without ever storing or re-sending a raw access token.
    """
    return signing.dumps({"access_id": str(access.id)}, salt=ACCESS_REFERENCE_SALT)


def resolve_access_reference(reference: str) -> PatientAccess:
    try:
        payload = signing.loads(reference, salt=ACCESS_REFERENCE_SALT)
    except signing.BadSignature as exc:
        raise PatientAccessError() from exc
    access = (
        PatientAccess.objects.select_related("patient", "organization")
        .filter(id=payload.get("access_id"))
        .first()
    )
    if access is None or not access.is_usable:
        raise PatientAccessError()
    return access


def build_resume_url(access: PatientAccess, assignment_id: str | None = None) -> str:
    url = f"{settings.FRONTEND_BASE_URL}/portal/resume/{access_reference(access)}"
    return f"{url}?assignment={assignment_id}" if assignment_id else url


def usable_access_for(patient: Patient) -> PatientAccess | None:
    """The grant a notification link should point at, if the patient has one."""
    return PatientAccess.objects.filter(patient=patient).usable().order_by("-created_at").first()


def revoke_access(*, access: PatientAccess, user=None, request=None) -> PatientAccess:
    access.revoke(by=user)
    record_audit(
        action=AuditAction.PATIENT_ACCESS_REVOKED,
        organization=access.organization,
        request=request,
        actor_user=user,
        resource=access,
        metadata={"patient_id": str(access.patient_id)},
    )
    return access


def start_challenge(*, raw_token: str, request=None) -> AccessChallenge:
    """Step 1 of patient sign-in from an invitation link."""
    access = PatientAccess.find_by_raw_token(raw_token)
    if access is None or not access.is_usable:
        raise PatientAccessError()
    return start_challenge_for_access(access=access, request=request)


def start_challenge_for_access(*, access: PatientAccess, request=None) -> AccessChallenge:
    """Send a one-time code for an already resolved access grant."""
    if not access.is_usable:
        raise PatientAccessError()

    recent = AccessChallenge.objects.filter(
        access=access, created_at__gt=timezone.now() - timedelta(minutes=1)
    ).count()
    if recent >= 3:
        raise RateLimited("Too many codes requested. Please wait a minute and try again.")

    code = generate_otp()
    challenge = AccessChallenge.objects.create(
        access=access,
        code_hash=hash_token(code),
        channel=access.delivery_channel,
        destination_hint=access.masked_destination,
        expires_at=in_seconds(settings.OTP_TTL_SECONDS),
        ip_address=client_ip(request) if request is not None else None,
    )

    notify(
        organization=access.organization,
        notification_type=NotificationType.ACCESS_OTP,
        patient=access.patient,
        channels=(
            (NotificationChannel.SMS,)
            if access.delivery_channel == AccessDeliveryChannel.SMS
            else (NotificationChannel.EMAIL,)
        ),
        context={
            "code": code,
            "organization_name": access.organization.name,
            "expires_in_minutes": max(settings.OTP_TTL_SECONDS // 60, 1),
            "patient_name": access.patient.first_name,
        },
    )

    record_audit(
        action=AuditAction.PATIENT_OTP_REQUESTED,
        organization=access.organization,
        request=request,
        actor_patient=access.patient,
        resource=challenge,
        metadata={"channel": access.delivery_channel},
    )

    # Development only: lets the local environment complete sign-in without a mail server.
    challenge.debug_code = code if settings.EXPOSE_OTP_IN_RESPONSE else None
    return challenge


def verify_challenge(*, challenge_id: str, code: str, request=None) -> tuple[PatientAccess, str]:
    """Step 2: exchange a valid code for a patient session token."""
    challenge = (
        AccessChallenge.objects.select_related("access", "access__patient", "access__organization")
        .filter(id=challenge_id)
        .first()
    )
    if challenge is None or not challenge.is_open:
        raise PatientAccessError("That code has expired. Request a new one.")

    if challenge.attempts >= settings.OTP_MAX_ATTEMPTS:
        raise RateLimited("Too many incorrect attempts. Request a new code.")

    challenge.attempts += 1
    challenge.save(update_fields=["attempts", "updated_at"])

    if not tokens_equal(str(code).strip(), challenge.code_hash):
        record_audit(
            action=AuditAction.PATIENT_OTP_FAILED,
            organization=challenge.access.organization,
            request=request,
            actor_patient=challenge.access.patient,
            resource=challenge,
            metadata={"attempt": challenge.attempts},
        )
        raise PatientAccessError("That code is not correct.")

    access = challenge.access
    if not access.is_usable:
        raise PatientAccessError()

    challenge.consume()
    access.touch()

    record_audit(
        action=AuditAction.PATIENT_ACCESS_USED,
        organization=access.organization,
        request=request,
        actor_patient=access.patient,
        resource=access,
    )
    return access, issue_patient_session(access)


def issue_patient_session(access: PatientAccess) -> str:
    """Signed, expiring session token bound to one access grant."""
    return signing.dumps(
        {
            "access_id": str(access.id),
            "patient_id": str(access.patient_id),
            "organization_id": str(access.organization_id),
        },
        salt=PATIENT_SESSION_SALT,
    )


def read_patient_session(token: str) -> dict[str, str]:
    """Validate a session token's signature and age. Raises PatientAccessError."""
    try:
        return signing.loads(
            token, salt=PATIENT_SESSION_SALT, max_age=settings.PATIENT_SESSION_LIFETIME
        )
    except signing.SignatureExpired as exc:
        raise PatientAccessError("Your session has expired. Please sign in again.") from exc
    except signing.BadSignature as exc:
        raise PatientAccessError("Your session is not valid. Please sign in again.") from exc


def update_patient_self_service(*, patient: Patient, data: dict[str, Any], request=None) -> Patient:
    """Fields a patient is permitted to change about themselves."""
    editable = {"phone", "email", "address", "emergency_contact_name", "emergency_contact_phone"}
    changed: list[str] = []
    for key, value in data.items():
        if key in editable and getattr(patient, key) != value:
            setattr(patient, key, value)
            changed.append(key)
    if changed:
        patient.full_clean(exclude=["organization", "created_by"])
        patient.save(update_fields=[*changed, "updated_at"])
        record_audit(
            action=AuditAction.PATIENT_PROFILE_UPDATED,
            organization=patient.organization,
            request=request,
            actor_patient=patient,
            resource=patient,
            metadata={"fields": changed},
        )
    return patient
