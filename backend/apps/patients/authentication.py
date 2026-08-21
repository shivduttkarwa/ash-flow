"""Patient portal authentication.

Patients never get a staff JWT. They hold a signed, expiring session cookie that is bound
to one `PatientAccess` grant; every request re-checks that the grant is still valid and the
patient is still active, so revoking access takes effect immediately.
"""

from __future__ import annotations

from django.conf import settings
from django.middleware.csrf import CsrfViewMiddleware
from rest_framework import authentication, exceptions

from apps.patients.models import Patient, PatientAccess
from apps.patients.services import PatientAccessError, read_patient_session


class _CSRFCheck(CsrfViewMiddleware):
    def _reject(self, request, reason):
        return reason


class PatientPrincipal:
    """Adapter so DRF sees an authenticated actor without granting any staff rights."""

    is_active = True
    is_staff = False
    is_superuser = False

    def __init__(self, patient: Patient, access: PatientAccess) -> None:
        self.patient = patient
        self.access = access
        self.id = patient.id
        self.pk = patient.id

    @property
    def is_authenticated(self) -> bool:
        return True

    @property
    def is_anonymous(self) -> bool:
        return False

    def __str__(self) -> str:
        return f"patient:{self.patient.patient_number}"


class PatientSessionAuthentication(authentication.BaseAuthentication):
    def authenticate(self, request):
        raw = request.COOKIES.get(settings.PATIENT_COOKIE)
        if not raw:
            return None

        try:
            payload = read_patient_session(raw)
        except PatientAccessError as exc:
            raise exceptions.AuthenticationFailed(str(exc.detail)) from exc

        access = (
            PatientAccess.objects.select_related("patient", "organization")
            .filter(id=payload.get("access_id"))
            .first()
        )
        if access is None or not access.is_usable:
            raise exceptions.AuthenticationFailed(
                "Your access has been revoked. Please contact the clinic."
            )
        if str(access.patient_id) != payload.get("patient_id"):
            raise exceptions.AuthenticationFailed("Your session is not valid.")

        self._enforce_csrf(request)

        principal = PatientPrincipal(access.patient, access)
        request.patient = access.patient
        request.patient_access = access
        request.organization = access.organization
        underlying = getattr(request, "_request", None)
        if underlying is not None:
            underlying.patient = access.patient
            underlying.patient_access = access
            underlying.organization = access.organization
        return principal, None

    @staticmethod
    def _enforce_csrf(request) -> None:
        if request.method in ("GET", "HEAD", "OPTIONS", "TRACE"):
            return
        check = _CSRFCheck(lambda req: None)
        check.process_request(request)
        reason = check.process_view(request, None, (), {})
        if reason:
            raise exceptions.PermissionDenied(f"CSRF verification failed: {reason}")

    def authenticate_header(self, request) -> str:
        return "Cookie"


def set_patient_cookie(response, token: str):
    response.set_cookie(
        settings.PATIENT_COOKIE,
        token,
        max_age=settings.PATIENT_SESSION_LIFETIME,
        path="/",
        httponly=True,
        secure=settings.AUTH_COOKIE_SECURE,
        samesite=settings.AUTH_COOKIE_SAMESITE,
        domain=settings.AUTH_COOKIE_DOMAIN,
    )
    return response


def clear_patient_cookie(response):
    response.delete_cookie(settings.PATIENT_COOKIE, path="/", domain=settings.AUTH_COOKIE_DOMAIN)
    return response
