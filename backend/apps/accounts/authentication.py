"""Cookie based JWT authentication for staff users.

Access and refresh tokens live in HttpOnly cookies so that no JavaScript on the page can
read them. Because the browser attaches cookies automatically, every unsafe request is
additionally protected by Django's CSRF double-submit token.

An `Authorization: Bearer <token>` header is still accepted for non-browser clients; header
authentication is not vulnerable to CSRF so no token check is applied there.
"""

from __future__ import annotations

from django.conf import settings
from django.middleware.csrf import CsrfViewMiddleware
from rest_framework import exceptions
from rest_framework_simplejwt.authentication import JWTAuthentication
from rest_framework_simplejwt.exceptions import InvalidToken, TokenError
from rest_framework_simplejwt.tokens import RefreshToken


class _CSRFCheck(CsrfViewMiddleware):
    def _reject(self, request, reason):
        return reason


class CookieJWTAuthentication(JWTAuthentication):
    def authenticate(self, request):
        header = self.get_header(request)
        if header is not None:
            raw_token = self.get_raw_token(header)
            if raw_token is None:
                return None
            validated = self.get_validated_token(raw_token)
            return self.get_user(validated), validated

        raw = request.COOKIES.get(settings.AUTH_COOKIE_ACCESS)
        if not raw:
            return None

        validated = self.get_validated_token(raw.encode())
        user = self.get_user(validated)
        self._enforce_csrf(request)
        return user, validated

    @staticmethod
    def _enforce_csrf(request) -> None:
        if request.method in ("GET", "HEAD", "OPTIONS", "TRACE"):
            return
        check = _CSRFCheck(lambda req: None)
        check.process_request(request)
        reason = check.process_view(request, None, (), {})
        if reason:
            raise exceptions.PermissionDenied(f"CSRF verification failed: {reason}")


def issue_tokens(user) -> tuple[str, str]:
    """Return (access, refresh) for a freshly authenticated user."""
    refresh = RefreshToken.for_user(user)
    refresh["email"] = user.email
    return str(refresh.access_token), str(refresh)


def rotate_refresh(raw_refresh: str) -> tuple[str, str]:
    """Validate a refresh token and return a fresh (access, refresh) pair."""
    try:
        token = RefreshToken(raw_refresh)
    except TokenError as exc:  # pragma: no cover - message varies by cause
        raise InvalidToken("Your session has expired. Please sign in again.") from exc
    access = str(token.access_token)
    if settings.SIMPLE_JWT.get("ROTATE_REFRESH_TOKENS"):
        token.set_jti()
        token.set_exp()
        token.set_iat()
    return access, str(token)


def _cookie_kwargs() -> dict:
    return {
        "httponly": True,
        "secure": settings.AUTH_COOKIE_SECURE,
        "samesite": settings.AUTH_COOKIE_SAMESITE,
        "domain": settings.AUTH_COOKIE_DOMAIN,
    }


def set_auth_cookies(response, access: str, refresh: str | None = None):
    response.set_cookie(
        settings.AUTH_COOKIE_ACCESS,
        access,
        max_age=settings.ACCESS_TOKEN_LIFETIME,
        path="/",
        **_cookie_kwargs(),
    )
    if refresh is not None:
        response.set_cookie(
            settings.AUTH_COOKIE_REFRESH,
            refresh,
            max_age=settings.REFRESH_TOKEN_LIFETIME,
            path="/api/v1/auth/",
            **_cookie_kwargs(),
        )
    return response


def clear_auth_cookies(response):
    response.delete_cookie(
        settings.AUTH_COOKIE_ACCESS, path="/", domain=settings.AUTH_COOKIE_DOMAIN
    )
    response.delete_cookie(
        settings.AUTH_COOKIE_REFRESH,
        path="/api/v1/auth/",
        domain=settings.AUTH_COOKIE_DOMAIN,
    )
    return response
