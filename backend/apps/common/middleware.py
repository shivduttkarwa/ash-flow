"""Request scoped middleware: correlation ids and structured access logs."""

from __future__ import annotations

import logging
import time
import uuid
from collections.abc import Callable

from django.http import HttpRequest, HttpResponse

from apps.common.logging import reset_log_context, set_log_actor, set_request_id

logger = logging.getLogger("ashflow.access")

REQUEST_ID_HEADER = "HTTP_X_REQUEST_ID"
MAX_REQUEST_ID_LENGTH = 64


class RequestIDMiddleware:
    def __init__(self, get_response: Callable[[HttpRequest], HttpResponse]) -> None:
        self.get_response = get_response

    def __call__(self, request: HttpRequest) -> HttpResponse:
        inbound = request.META.get(REQUEST_ID_HEADER, "")
        request_id = inbound[:MAX_REQUEST_ID_LENGTH] if inbound else uuid.uuid4().hex
        request.request_id = request_id
        set_request_id(request_id)
        try:
            response = self.get_response(request)
        finally:
            reset_log_context()
        response["X-Request-ID"] = request_id
        return response


class AccessLogMiddleware:
    """Emits one structured line per request. Never logs bodies or query values."""

    def __init__(self, get_response: Callable[[HttpRequest], HttpResponse]) -> None:
        self.get_response = get_response

    def __call__(self, request: HttpRequest) -> HttpResponse:
        started = time.perf_counter()
        response = self.get_response(request)
        duration_ms = round((time.perf_counter() - started) * 1000, 2)

        user = getattr(request, "user", None)
        user_id = str(user.id) if getattr(user, "is_authenticated", False) else None
        organization = getattr(request, "organization", None)
        organization_id = str(organization.id) if organization is not None else None
        set_log_actor(user_id, organization_id)

        logger.info(
            "%s %s %s",
            request.method,
            request.path,
            response.status_code,
            extra={
                "context": {
                    "method": request.method,
                    "path": request.path,
                    "status_code": response.status_code,
                    "duration_ms": duration_ms,
                }
            },
        )
        return response
