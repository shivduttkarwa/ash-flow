"""Consistent API error envelope.

Every error response has the shape::

    {"error": {"code": "VALIDATION_ERROR", "message": "...", "fields": {...}}}

Internal exception details never reach the client; they go to the logs with the request id.
"""

from __future__ import annotations

import logging
from typing import Any

from django.core.exceptions import PermissionDenied as DjangoPermissionDenied
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import IntegrityError
from django.http import Http404
from rest_framework import status
from rest_framework.exceptions import APIException
from rest_framework.response import Response
from rest_framework.views import exception_handler as drf_exception_handler

from apps.common.logging import get_request_id

logger = logging.getLogger("ashflow.errors")

STATUS_CODE_MAP = {
    status.HTTP_400_BAD_REQUEST: "VALIDATION_ERROR",
    status.HTTP_401_UNAUTHORIZED: "NOT_AUTHENTICATED",
    status.HTTP_403_FORBIDDEN: "PERMISSION_DENIED",
    status.HTTP_404_NOT_FOUND: "NOT_FOUND",
    status.HTTP_405_METHOD_NOT_ALLOWED: "METHOD_NOT_ALLOWED",
    status.HTTP_409_CONFLICT: "CONFLICT",
    status.HTTP_415_UNSUPPORTED_MEDIA_TYPE: "UNSUPPORTED_MEDIA_TYPE",
    status.HTTP_429_TOO_MANY_REQUESTS: "RATE_LIMITED",
    status.HTTP_500_INTERNAL_SERVER_ERROR: "INTERNAL_ERROR",
}

DEFAULT_MESSAGES = {
    status.HTTP_400_BAD_REQUEST: "Please correct the highlighted fields.",
    status.HTTP_401_UNAUTHORIZED: "Authentication is required.",
    status.HTTP_403_FORBIDDEN: "You do not have permission to perform this action.",
    status.HTTP_404_NOT_FOUND: "The requested resource was not found.",
    status.HTTP_409_CONFLICT: "The request conflicts with the current state.",
    status.HTTP_429_TOO_MANY_REQUESTS: "Too many requests. Please try again shortly.",
    status.HTTP_500_INTERNAL_SERVER_ERROR: "Something went wrong. Please try again.",
}


class ApplicationError(APIException):
    """Base class for domain errors that map cleanly onto an HTTP response."""

    status_code = status.HTTP_400_BAD_REQUEST
    default_code = "APPLICATION_ERROR"
    default_detail = "The request could not be completed."

    def __init__(
        self,
        detail: str | None = None,
        code: str | None = None,
        fields: dict[str, list[str]] | None = None,
    ) -> None:
        super().__init__(detail or self.default_detail, code or self.default_code)
        self.error_code = code or self.default_code
        self.fields = fields or {}


class NotFoundError(ApplicationError):
    status_code = status.HTTP_404_NOT_FOUND
    default_code = "NOT_FOUND"
    default_detail = "The requested resource was not found."


class ConflictError(ApplicationError):
    status_code = status.HTTP_409_CONFLICT
    default_code = "CONFLICT"
    default_detail = "The request conflicts with the current state of the resource."


class InvalidStateTransition(ApplicationError):
    status_code = status.HTTP_409_CONFLICT
    default_code = "INVALID_STATE_TRANSITION"
    default_detail = "That status change is not allowed."


class FormValidationError(ApplicationError):
    status_code = status.HTTP_400_BAD_REQUEST
    default_code = "FORM_VALIDATION_ERROR"
    default_detail = "Please correct the highlighted fields."


class RateLimited(ApplicationError):
    status_code = status.HTTP_429_TOO_MANY_REQUESTS
    default_code = "RATE_LIMITED"
    default_detail = "Too many requests. Please try again shortly."


def _flatten(detail: Any) -> tuple[str | None, dict[str, Any]]:
    """Split a DRF detail structure into a top level message and per-field errors."""
    if isinstance(detail, dict):
        fields: dict[str, Any] = {}
        message: str | None = None
        for key, value in detail.items():
            if key in {"detail", "non_field_errors"}:
                message = _first_string(value)
                continue
            fields[key] = _as_list(value)
        return message, fields
    if isinstance(detail, list):
        return _first_string(detail), {}
    return str(detail), {}


def _as_list(value: Any) -> Any:
    if isinstance(value, dict):
        return {key: _as_list(item) for key, item in value.items()}
    if isinstance(value, list):
        return [
            str(item) if not isinstance(item, (dict, list)) else _as_list(item) for item in value
        ]
    return [str(value)]


def _first_string(value: Any) -> str:
    if isinstance(value, list) and value:
        return _first_string(value[0])
    if isinstance(value, dict) and value:
        return _first_string(next(iter(value.values())))
    return str(value)


def api_exception_handler(exc: Exception, context: dict[str, Any]) -> Response | None:
    if isinstance(exc, DjangoValidationError):
        exc = FormValidationError(
            detail=DEFAULT_MESSAGES[status.HTTP_400_BAD_REQUEST],
            fields=getattr(exc, "message_dict", None) or {"non_field_errors": exc.messages},
        )
    elif isinstance(exc, Http404):
        exc = APIException(DEFAULT_MESSAGES[status.HTTP_404_NOT_FOUND])
        exc.status_code = status.HTTP_404_NOT_FOUND
    elif isinstance(exc, DjangoPermissionDenied):
        exc = APIException(DEFAULT_MESSAGES[status.HTTP_403_FORBIDDEN])
        exc.status_code = status.HTTP_403_FORBIDDEN
    elif isinstance(exc, IntegrityError):
        logger.warning("Integrity error: %s", exc)
        exc = ConflictError("This action conflicts with existing data.")

    response = drf_exception_handler(exc, context)

    if response is None:
        logger.exception("Unhandled server error", exc_info=exc)
        return Response(
            {
                "error": {
                    "code": "INTERNAL_ERROR",
                    "message": DEFAULT_MESSAGES[status.HTTP_500_INTERNAL_SERVER_ERROR],
                    "fields": {},
                    "request_id": get_request_id(),
                }
            },
            status=status.HTTP_500_INTERNAL_SERVER_ERROR,
        )

    message, fields = _flatten(response.data)
    if isinstance(exc, ApplicationError) and exc.fields:
        fields = {**fields, **_as_list(exc.fields)}

    code = getattr(exc, "default_code", None)
    if isinstance(exc, APIException) and isinstance(exc.detail, (str, list)):
        code = getattr(exc.detail, "code", None) or code
    if not code or code in {"error", "invalid", "throttled", "not_authenticated"}:
        code = STATUS_CODE_MAP.get(response.status_code, "ERROR")
    if isinstance(exc, ApplicationError):
        code = exc.error_code

    response.data = {
        "error": {
            "code": str(code).upper(),
            "message": message or DEFAULT_MESSAGES.get(response.status_code, "Request failed."),
            "fields": fields,
            "request_id": get_request_id(),
        }
    }
    return response
