"""Message bodies.

Templates receive only non-clinical context (names, form titles, due dates, links). Form
answers are never rendered into an email or SMS.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from apps.notifications.constants import NotificationType


@dataclass(frozen=True)
class RenderedMessage:
    subject: str
    body: str
    action_url: str = ""


def _get(context: dict[str, Any], key: str, default: str = "") -> str:
    value = context.get(key, default)
    return "" if value is None else str(value)


def form_assigned(context: dict[str, Any]) -> RenderedMessage:
    due = _get(context, "due_at_display")
    due_line = f"It is due by {due}." if due else "Please complete it when you can."
    return RenderedMessage(
        subject=f"{_get(context, 'form_name')} is ready for you",
        body=(
            f"Hello {_get(context, 'patient_name')},\n\n"
            f"{_get(context, 'organization_name')} has sent you the form "
            f"\"{_get(context, 'form_name')}\". {due_line}\n\n"
            "Open the secure link below to complete it."
        ),
        action_url=_get(context, "action_url"),
    )


def form_reminder(context: dict[str, Any]) -> RenderedMessage:
    due = _get(context, "due_at_display")
    return RenderedMessage(
        subject=f"Reminder: {_get(context, 'form_name')}",
        body=(
            f"Hello {_get(context, 'patient_name')},\n\n"
            f"This is a reminder that \"{_get(context, 'form_name')}\" is still waiting for you"
            + (f", due {due}." if due else ".")
            + "\n\nIt only takes a few minutes."
        ),
        action_url=_get(context, "action_url"),
    )


def form_overdue(context: dict[str, Any]) -> RenderedMessage:
    return RenderedMessage(
        subject=f"Overdue: {_get(context, 'form_name')}",
        body=(
            f"Hello {_get(context, 'patient_name')},\n\n"
            f"\"{_get(context, 'form_name')}\" is now past its due date. "
            "You can still complete it using the link below."
        ),
        action_url=_get(context, "action_url"),
    )


def submission_received(context: dict[str, Any]) -> RenderedMessage:
    return RenderedMessage(
        subject=f"New submission: {_get(context, 'form_name')}",
        body=(
            f"{_get(context, 'patient_name')} ({_get(context, 'patient_number')}) submitted "
            f"\"{_get(context, 'form_name')}\".\n\nOpen the submission to review it."
        ),
        action_url=_get(context, "action_url"),
    )


def submission_reviewed(context: dict[str, Any]) -> RenderedMessage:
    return RenderedMessage(
        subject=f"Your {_get(context, 'form_name')} has been reviewed",
        body=(
            f"Hello {_get(context, 'patient_name')},\n\n"
            f"Your submission for \"{_get(context, 'form_name')}\" has been reviewed by "
            f"{_get(context, 'organization_name')}. Thank you."
        ),
        action_url=_get(context, "action_url"),
    )


def submission_reopened(context: dict[str, Any]) -> RenderedMessage:
    reason = _get(context, "reason")
    return RenderedMessage(
        subject=f"Action needed: {_get(context, 'form_name')}",
        body=(
            f"Hello {_get(context, 'patient_name')},\n\n"
            f"{_get(context, 'organization_name')} has asked you to review your answers for "
            f"\"{_get(context, 'form_name')}\"."
            + (f"\n\nNote from the clinic: {reason}" if reason else "")
        ),
        action_url=_get(context, "action_url"),
    )


def access_invitation(context: dict[str, Any]) -> RenderedMessage:
    return RenderedMessage(
        subject=f"Your secure link to {_get(context, 'organization_name')}",
        body=(
            f"Hello {_get(context, 'patient_name')},\n\n"
            f"{_get(context, 'organization_name')} has set up secure access for your forms.\n\n"
            "Open the link below. You will be asked for a one-time code sent to you at that "
            "moment, so the link on its own is not enough to see your information.\n\n"
            "Do not forward this message."
        ),
        action_url=_get(context, "action_url"),
    )


def access_otp(context: dict[str, Any]) -> RenderedMessage:
    return RenderedMessage(
        subject=f"Your {_get(context, 'organization_name')} access code",
        body=(
            f"Your one-time access code is {_get(context, 'code')}.\n\n"
            f"It expires in {_get(context, 'expires_in_minutes')} minutes. "
            "If you did not request it, you can ignore this message."
        ),
    )


def staff_invitation(context: dict[str, Any]) -> RenderedMessage:
    return RenderedMessage(
        subject=f"You have been added to {_get(context, 'organization_name')}",
        body=(
            f"Hello {_get(context, 'user_name')},\n\n"
            f"You have been added to {_get(context, 'organization_name')} as "
            f"{_get(context, 'role_label')}.\n\n"
            "Use the link below to choose a password and sign in."
        ),
        action_url=_get(context, "action_url"),
    )


def password_reset(context: dict[str, Any]) -> RenderedMessage:
    return RenderedMessage(
        subject="Reset your password",
        body=(
            f"Hello {_get(context, 'user_name')},\n\n"
            "Use the link below to choose a new password. It expires in "
            f"{_get(context, 'expires_in_minutes')} minutes.\n\n"
            "If you did not request this, no action is needed."
        ),
        action_url=_get(context, "action_url"),
    )


RENDERERS: dict[str, Callable[[dict[str, Any]], RenderedMessage]] = {
    NotificationType.FORM_ASSIGNED: form_assigned,
    NotificationType.FORM_REMINDER: form_reminder,
    NotificationType.FORM_OVERDUE: form_overdue,
    NotificationType.SUBMISSION_RECEIVED: submission_received,
    NotificationType.SUBMISSION_REVIEWED: submission_reviewed,
    NotificationType.SUBMISSION_REOPENED: submission_reopened,
    NotificationType.ACCESS_INVITATION: access_invitation,
    NotificationType.ACCESS_OTP: access_otp,
    NotificationType.STAFF_INVITATION: staff_invitation,
    NotificationType.PASSWORD_RESET: password_reset,
}


def render(notification_type: str, context: dict[str, Any]) -> RenderedMessage:
    renderer = RENDERERS.get(notification_type)
    if renderer is None:
        raise KeyError(f"No message template registered for {notification_type}")
    return renderer(context)
