"""OpenAPI extensions so the generated schema describes how auth actually works."""

from __future__ import annotations

from django.conf import settings
from drf_spectacular.extensions import OpenApiAuthenticationExtension


class CookieJWTScheme(OpenApiAuthenticationExtension):
    target_class = "apps.accounts.authentication.CookieJWTAuthentication"
    name = "staffSession"

    def get_security_definition(self, auto_schema) -> dict:
        return {
            "type": "apiKey",
            "in": "cookie",
            "name": settings.AUTH_COOKIE_ACCESS,
            "description": (
                "HttpOnly access-token cookie set by `POST /api/v1/auth/login/`. "
                "Unsafe methods must also send the `X-CSRFToken` header echoing the "
                "`csrftoken` cookie."
            ),
        }


class PatientSessionScheme(OpenApiAuthenticationExtension):
    target_class = "apps.patients.authentication.PatientSessionAuthentication"
    name = "patientSession"

    def get_security_definition(self, auto_schema) -> dict:
        return {
            "type": "apiKey",
            "in": "cookie",
            "name": settings.PATIENT_COOKIE,
            "description": (
                "HttpOnly portal-session cookie set by "
                "`POST /api/v1/patient/access/confirm/` once the one-time code has been "
                "verified. Grants access to that patient's own records only."
            ),
        }
