"""Structured logging helpers.

A request id is generated (or taken from the inbound `X-Request-ID` header) by
`RequestIDMiddleware` and stored in a context variable so every log line emitted while
handling that request can be correlated.
"""

from __future__ import annotations

import json
import logging
from contextvars import ContextVar
from typing import Any

_request_id: ContextVar[str] = ContextVar("request_id", default="-")
_user_id: ContextVar[str] = ContextVar("user_id", default="-")
_organization_id: ContextVar[str] = ContextVar("organization_id", default="-")

SENSITIVE_KEYS = frozenset(
    {
        "password",
        "new_password",
        "current_password",
        "token",
        "access_token",
        "refresh_token",
        "otp",
        "code",
        "secret",
        "authorization",
        "answers",
        "aws_secret_access_key",
    }
)


def set_request_id(value: str) -> None:
    _request_id.set(value)


def get_request_id() -> str:
    return _request_id.get()


def set_log_actor(user_id: str | None, organization_id: str | None) -> None:
    _user_id.set(user_id or "-")
    _organization_id.set(organization_id or "-")


def reset_log_context() -> None:
    _request_id.set("-")
    _user_id.set("-")
    _organization_id.set("-")


def scrub(payload: Any) -> Any:
    """Recursively drop values whose key looks sensitive. Used before logging payloads."""
    if isinstance(payload, dict):
        return {
            key: ("[redacted]" if key.lower() in SENSITIVE_KEYS else scrub(value))
            for key, value in payload.items()
        }
    if isinstance(payload, (list, tuple)):
        return [scrub(item) for item in payload]
    return payload


class RequestIDFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        record.request_id = get_request_id()
        record.user_id = _user_id.get()
        record.organization_id = _organization_id.get()
        return True


class JSONFormatter(logging.Formatter):
    """Emits one JSON object per log line."""

    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "timestamp": self.formatTime(record, "%Y-%m-%dT%H:%M:%S%z"),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
            "request_id": getattr(record, "request_id", "-"),
            "user_id": getattr(record, "user_id", "-"),
            "organization_id": getattr(record, "organization_id", "-"),
        }
        for key, value in getattr(record, "context", {}).items():
            if key not in payload:
                payload[key] = value
        if record.exc_info:
            payload["exception"] = self.formatException(record.exc_info)
        return json.dumps(payload, default=str)
