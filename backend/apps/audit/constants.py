"""Audit action vocabulary. Keep values stable: they are written to durable storage."""

from __future__ import annotations

from django.db import models


class AuditAction(models.TextChoices):
    USER_LOGIN = "USER_LOGIN", "User logged in"
    USER_LOGIN_FAILED = "USER_LOGIN_FAILED", "User login failed"
    USER_LOGOUT = "USER_LOGOUT", "User logged out"
    USER_PASSWORD_CHANGED = "USER_PASSWORD_CHANGED", "User password changed"
    USER_PASSWORD_RESET_REQUESTED = "USER_PASSWORD_RESET_REQUESTED", "Password reset requested"
    USER_PASSWORD_RESET_COMPLETED = "USER_PASSWORD_RESET_COMPLETED", "Password reset completed"

    ORGANIZATION_UPDATED = "ORGANIZATION_UPDATED", "Organization updated"
    MEMBER_INVITED = "MEMBER_INVITED", "Member invited"
    MEMBER_UPDATED = "MEMBER_UPDATED", "Member updated"
    MEMBER_REMOVED = "MEMBER_REMOVED", "Member removed"

    PATIENT_CREATED = "PATIENT_CREATED", "Patient created"
    PATIENT_UPDATED = "PATIENT_UPDATED", "Patient updated"
    PATIENT_ARCHIVED = "PATIENT_ARCHIVED", "Patient archived"
    PATIENT_RESTORED = "PATIENT_RESTORED", "Patient restored"
    PATIENT_RECORD_VIEWED = "PATIENT_RECORD_VIEWED", "Patient record viewed"
    PATIENT_ACCESS_CREATED = "PATIENT_ACCESS_CREATED", "Patient access created"
    PATIENT_ACCESS_REVOKED = "PATIENT_ACCESS_REVOKED", "Patient access revoked"
    PATIENT_ACCESS_USED = "PATIENT_ACCESS_USED", "Patient access used"
    PATIENT_OTP_REQUESTED = "PATIENT_OTP_REQUESTED", "Patient OTP requested"
    PATIENT_OTP_FAILED = "PATIENT_OTP_FAILED", "Patient OTP verification failed"
    PATIENT_SESSION_ENDED = "PATIENT_SESSION_ENDED", "Patient session ended"
    PATIENT_PROFILE_UPDATED = "PATIENT_PROFILE_UPDATED", "Patient updated own profile"

    FORM_CREATED = "FORM_CREATED", "Form created"
    FORM_UPDATED = "FORM_UPDATED", "Form updated"
    FORM_ARCHIVED = "FORM_ARCHIVED", "Form archived"
    FORM_VERSION_CREATED = "FORM_VERSION_CREATED", "Form version created"
    FORM_VERSION_UPDATED = "FORM_VERSION_UPDATED", "Form draft version updated"
    FORM_VERSION_PUBLISHED = "FORM_VERSION_PUBLISHED", "Form version published"

    ASSIGNMENT_CREATED = "ASSIGNMENT_CREATED", "Assignment created"
    ASSIGNMENT_UPDATED = "ASSIGNMENT_UPDATED", "Assignment updated"
    ASSIGNMENT_CANCELLED = "ASSIGNMENT_CANCELLED", "Assignment cancelled"
    ASSIGNMENT_EXPIRED = "ASSIGNMENT_EXPIRED", "Assignment expired"
    ASSIGNMENT_OVERDUE = "ASSIGNMENT_OVERDUE", "Assignment marked overdue"

    SUBMISSION_CREATED = "SUBMISSION_CREATED", "Submission created"
    SUBMISSION_VIEWED = "SUBMISSION_VIEWED", "Submission viewed"
    SUBMISSION_REVIEWED = "SUBMISSION_REVIEWED", "Submission reviewed"
    SUBMISSION_REOPENED = "SUBMISSION_REOPENED", "Submission reopened"

    SCHEDULE_CREATED = "SCHEDULE_CREATED", "Schedule created"
    SCHEDULE_UPDATED = "SCHEDULE_UPDATED", "Schedule updated"
    SCHEDULE_RUN = "SCHEDULE_RUN", "Schedule generated assignments"

    DOCUMENT_UPLOAD_REQUESTED = "DOCUMENT_UPLOAD_REQUESTED", "Document upload requested"
    DOCUMENT_UPLOADED = "DOCUMENT_UPLOADED", "Document uploaded"
    DOCUMENT_DOWNLOADED = "DOCUMENT_DOWNLOADED", "Document downloaded"
    DOCUMENT_DELETED = "DOCUMENT_DELETED", "Document deleted"

    NOTIFICATION_SENT = "NOTIFICATION_SENT", "Notification sent"
    NOTIFICATION_FAILED = "NOTIFICATION_FAILED", "Notification failed"


class ActorType(models.TextChoices):
    USER = "USER", "Staff user"
    PATIENT = "PATIENT", "Patient"
    SYSTEM = "SYSTEM", "System"
