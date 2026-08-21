"""Submission review states."""

from __future__ import annotations

from django.db import models


class SubmissionStatus(models.TextChoices):
    SUBMITTED = "SUBMITTED", "Submitted"
    UNDER_REVIEW = "UNDER_REVIEW", "Under review"
    REVIEWED = "REVIEWED", "Reviewed"
    SUPERSEDED = "SUPERSEDED", "Superseded by a newer submission"


#: Submissions still waiting for clinical attention.
OPEN_REVIEW_STATUSES = (SubmissionStatus.SUBMITTED, SubmissionStatus.UNDER_REVIEW)
