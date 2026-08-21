"""Small cross-cutting helpers: secure tokens, OTP codes, slugs, timezone maths."""

from __future__ import annotations

import hashlib
import hmac
import secrets
import string
import zoneinfo
from datetime import date, datetime, time, timedelta

from django.utils import timezone
from django.utils.text import slugify

TOKEN_BYTES = 32
OTP_ALPHABET = string.digits


def generate_token(nbytes: int = TOKEN_BYTES) -> str:
    """Cryptographically random URL-safe token. Only ever shown to the recipient once."""
    return secrets.token_urlsafe(nbytes)


def hash_token(raw: str) -> str:
    """Tokens are stored hashed so a database read cannot impersonate a patient."""
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def tokens_equal(raw: str, stored_hash: str) -> bool:
    return hmac.compare_digest(hash_token(raw), stored_hash)


def generate_otp(length: int = 6) -> str:
    return "".join(secrets.choice(OTP_ALPHABET) for _ in range(length))


def unique_slug(model, value: str, field: str = "slug", max_length: int = 60, **scope) -> str:
    """Slugify `value` and suffix it until it is unique for the given queryset scope."""
    base = slugify(value)[:max_length] or "org"
    candidate = base
    counter = 2
    while model.objects.filter(**{field: candidate}, **scope).exists():
        suffix = f"-{counter}"
        candidate = f"{base[: max_length - len(suffix)]}{suffix}"
        counter += 1
    return candidate


def get_timezone(name: str) -> zoneinfo.ZoneInfo:
    try:
        return zoneinfo.ZoneInfo(name)
    except Exception:  # noqa: BLE001 - unknown tz names fall back to UTC
        return zoneinfo.ZoneInfo("UTC")


def localise(moment: datetime, tz_name: str) -> datetime:
    """Convert an aware UTC datetime into the organization's local time."""
    return moment.astimezone(get_timezone(tz_name))


def combine_local(day: date, at: time, tz_name: str) -> datetime:
    """Build an aware datetime from a local calendar date and wall-clock time."""
    tz = get_timezone(tz_name)
    return datetime.combine(day, at).replace(tzinfo=tz)


def now() -> datetime:
    return timezone.now()


def in_seconds(seconds: int) -> datetime:
    return timezone.now() + timedelta(seconds=seconds)


def in_days(days: int) -> datetime:
    return timezone.now() + timedelta(days=days)


def client_ip(request) -> str | None:
    """Best-effort client IP. Trusts X-Forwarded-For only because Nginx rewrites it."""
    forwarded = request.META.get("HTTP_X_FORWARDED_FOR")
    if forwarded:
        return forwarded.split(",")[0].strip()[:45]
    remote = request.META.get("REMOTE_ADDR")
    return remote[:45] if remote else None


def user_agent(request) -> str:
    return (request.META.get("HTTP_USER_AGENT") or "")[:400]


def mask_email(value: str) -> str:
    if not value or "@" not in value:
        return ""
    local, _, domain = value.partition("@")
    visible = local[:2] if len(local) > 2 else local[:1]
    return f"{visible}{'*' * max(len(local) - len(visible), 1)}@{domain}"


def mask_phone(value: str) -> str:
    digits = "".join(char for char in value or "" if char.isdigit())
    if len(digits) < 4:
        return ""
    return f"{'*' * (len(digits) - 4)}{digits[-4:]}"
