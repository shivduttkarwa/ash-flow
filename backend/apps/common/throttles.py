"""Scoped throttles used on authentication and other sensitive endpoints."""

from __future__ import annotations

from rest_framework.throttling import SimpleRateThrottle


class _IdentifiedScopedThrottle(SimpleRateThrottle):
    """Throttles on client IP plus an endpoint supplied identifier (email, token, ...)."""

    scope = "login"
    identity_field: str | None = None

    def get_cache_key(self, request, view) -> str | None:
        ident = self.get_ident(request)
        extra = ""
        if self.identity_field and isinstance(request.data, dict):
            value = request.data.get(self.identity_field)
            if isinstance(value, str):
                extra = value.strip().lower()[:128]
        return self.cache_format % {"scope": self.scope, "ident": f"{ident}:{extra}"}


class LoginThrottle(_IdentifiedScopedThrottle):
    scope = "login"
    identity_field = "email"


class OTPRequestThrottle(_IdentifiedScopedThrottle):
    scope = "otp_request"
    identity_field = "token"


class OTPVerifyThrottle(_IdentifiedScopedThrottle):
    scope = "otp_verify"
    identity_field = "challenge_id"


class PatientAccessThrottle(_IdentifiedScopedThrottle):
    scope = "patient_access"
    identity_field = None


class PasswordResetThrottle(_IdentifiedScopedThrottle):
    scope = "password_reset"
    identity_field = "email"


class UploadThrottle(SimpleRateThrottle):
    scope = "uploads"

    def get_cache_key(self, request, view) -> str | None:
        actor = getattr(request.user, "id", None) or self.get_ident(request)
        return self.cache_format % {"scope": self.scope, "ident": str(actor)}
