"""The one supported way to write an audit entry."""

from __future__ import annotations

import logging
from typing import Any

from apps.audit.constants import ActorType, AuditAction
from apps.audit.models import AuditLog
from apps.common.logging import get_request_id, scrub
from apps.common.utils import client_ip, user_agent

logger = logging.getLogger("ashflow.audit")

MAX_METADATA_KEYS = 40


def record(
    *,
    action: AuditAction | str,
    organization=None,
    request=None,
    actor_user=None,
    actor_patient=None,
    resource=None,
    resource_type: str | None = None,
    resource_id: Any = None,
    metadata: dict[str, Any] | None = None,
) -> AuditLog | None:
    """Write one audit row. Never raises: auditing must not break a business action."""
    try:
        if request is not None:
            if actor_user is None:
                from django.contrib.auth import get_user_model

                candidate = getattr(request, "user", None)
                # A patient principal is not a User row; it is recorded as actor_patient.
                if isinstance(candidate, get_user_model()) and candidate.is_authenticated:
                    actor_user = candidate
            if actor_patient is None:
                actor_patient = getattr(request, "patient", None)
            if organization is None:
                organization = getattr(request, "organization", None)

        if resource is not None:
            resource_type = resource_type or resource.__class__.__name__
            resource_id = resource_id or getattr(resource, "pk", None)

        if actor_patient is not None:
            actor_type = ActorType.PATIENT
            actor_label = actor_patient.full_name
            if organization is None:
                organization = actor_patient.organization
        elif actor_user is not None:
            actor_type = ActorType.USER
            actor_label = actor_user.email
        else:
            actor_type = ActorType.SYSTEM
            actor_label = "system"

        cleaned = scrub(metadata or {})
        if isinstance(cleaned, dict) and len(cleaned) > MAX_METADATA_KEYS:
            cleaned = dict(list(cleaned.items())[:MAX_METADATA_KEYS])

        return AuditLog.objects.create(
            organization=organization,
            actor_type=actor_type,
            actor_user=actor_user if actor_type == ActorType.USER else None,
            actor_patient=actor_patient,
            actor_label=actor_label[:180],
            action=str(action),
            resource_type=(resource_type or "")[:48],
            resource_id=str(resource_id or "")[:64],
            metadata=cleaned,
            ip_address=client_ip(request) if request is not None else None,
            user_agent=user_agent(request) if request is not None else "",
            request_id=get_request_id(),
        )
    except Exception:  # noqa: BLE001 - auditing is best effort, never fatal
        logger.exception("Failed to write audit entry for action=%s", action)
        return None
