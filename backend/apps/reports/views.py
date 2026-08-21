"""Dashboard metrics and reporting.

Every figure is computed with an aggregate query scoped to the caller's organization; no
report ever loads rows into memory to count them.
"""

from __future__ import annotations

import csv
from datetime import date, datetime, time, timedelta

from django.db.models import Avg, Count, F, Q
from django.db.models.functions import TruncDate
from django.http import HttpResponse
from django.utils import timezone
from drf_spectacular.utils import extend_schema
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.assignments.constants import COMPLETED_STATUSES, OPEN_ASSIGNMENT_STATUSES
from apps.assignments.models import FormAssignment
from apps.common.permissions import IsOrganizationMember, resolve_membership
from apps.patients.constants import PatientStatus
from apps.patients.models import Patient
from apps.submissions.constants import OPEN_REVIEW_STATUSES
from apps.submissions.models import Submission

MAX_RANGE_DAYS = 366
DEFAULT_RANGE_DAYS = 30


def _range(request: Request) -> tuple[date, date]:
    today = timezone.now().date()
    try:
        days = int(request.query_params.get("days", DEFAULT_RANGE_DAYS))
    except (TypeError, ValueError):
        days = DEFAULT_RANGE_DAYS
    days = max(1, min(days, MAX_RANGE_DAYS))
    return today - timedelta(days=days - 1), today


class _OrganizationReportView(APIView):
    permission_classes = [IsOrganizationMember]

    @property
    def organization(self):
        return resolve_membership(self.request).organization


@extend_schema(tags=["reports"], responses={200: dict})
class DashboardView(_OrganizationReportView):
    """Headline numbers, trend series and recent activity for the staff dashboard."""

    def get(self, request: Request) -> Response:
        organization = self.organization
        now = timezone.now()
        start_date, end_date = _range(request)
        start = timezone.make_aware(datetime.combine(start_date, time.min))

        patients = Patient.objects.filter(organization=organization)
        assignments = FormAssignment.objects.filter(organization=organization)
        submissions = Submission.objects.filter(organization=organization)

        totals = patients.aggregate(
            total=Count("id"),
            active=Count("id", filter=Q(status=PatientStatus.ACTIVE)),
            archived=Count("id", filter=Q(status=PatientStatus.ARCHIVED)),
        )

        assignment_totals = assignments.aggregate(
            pending=Count("id", filter=Q(status__in=OPEN_ASSIGNMENT_STATUSES)),
            overdue=Count(
                "id",
                filter=Q(status__in=OPEN_ASSIGNMENT_STATUSES, due_at__lt=now, due_at__isnull=False),
            ),
            completed=Count("id", filter=Q(status__in=COMPLETED_STATUSES)),
            total=Count("id"),
        )

        submissions_today = submissions.filter(submitted_at__date=now.date()).count()
        awaiting_review = submissions.filter(
            status__in=OPEN_REVIEW_STATUSES, is_current=True
        ).count()

        completion_rate = 0.0
        if assignment_totals["total"]:
            completion_rate = round(
                assignment_totals["completed"] / assignment_totals["total"] * 100, 1
            )

        submission_series = list(
            submissions.filter(submitted_at__gte=start)
            .annotate(day=TruncDate("submitted_at"))
            .values("day")
            .annotate(count=Count("id"))
            .order_by("day")
        )
        assignment_series = list(
            assignments.filter(assigned_at__gte=start)
            .annotate(day=TruncDate("assigned_at"))
            .values("day")
            .annotate(
                assigned=Count("id"),
                completed=Count("id", filter=Q(status__in=COMPLETED_STATUSES)),
            )
            .order_by("day")
        )

        by_form = list(
            assignments.values(form_name=F("form_template__name"))
            .annotate(
                assigned=Count("id"),
                completed=Count("id", filter=Q(status__in=COMPLETED_STATUSES)),
                overdue=Count(
                    "id",
                    filter=Q(
                        status__in=OPEN_ASSIGNMENT_STATUSES, due_at__lt=now, due_at__isnull=False
                    ),
                ),
            )
            .order_by("-assigned")[:10]
        )
        for row in by_form:
            row["completion_rate"] = (
                round(row["completed"] / row["assigned"] * 100, 1) if row["assigned"] else 0.0
            )

        from apps.submissions.serializers import SubmissionListSerializer

        recent_submissions = submissions.with_related().order_by("-submitted_at")[:8]

        return Response(
            {
                "range": {"start": start_date, "end": end_date},
                "patients": totals,
                "assignments": assignment_totals,
                "submissions": {
                    "today": submissions_today,
                    "awaiting_review": awaiting_review,
                    "total": submissions.count(),
                },
                "completion_rate": completion_rate,
                "series": {
                    "submissions": [
                        {"date": row["day"], "count": row["count"]} for row in submission_series
                    ],
                    "assignments": [
                        {
                            "date": row["day"],
                            "assigned": row["assigned"],
                            "completed": row["completed"],
                        }
                        for row in assignment_series
                    ],
                },
                "by_form": by_form,
                "recent_submissions": SubmissionListSerializer(recent_submissions, many=True).data,
            }
        )


@extend_schema(tags=["reports"], responses={200: dict})
class ActivityReportView(_OrganizationReportView):
    """Per-patient activity: assigned, completed, overdue and last submission."""

    def get(self, request: Request) -> Response:
        organization = self.organization
        now = timezone.now()
        rows = (
            Patient.objects.filter(organization=organization)
            .exclude(status=PatientStatus.ARCHIVED)
            .annotate(
                assigned=Count("assignments", distinct=True),
                completed=Count(
                    "assignments",
                    filter=Q(assignments__status__in=COMPLETED_STATUSES),
                    distinct=True,
                ),
                overdue=Count(
                    "assignments",
                    filter=Q(
                        assignments__status__in=OPEN_ASSIGNMENT_STATUSES,
                        assignments__due_at__lt=now,
                    ),
                    distinct=True,
                ),
                submissions_count=Count("submissions", distinct=True),
            )
            .order_by("last_name", "first_name")[:500]
        )

        payload = [
            {
                "patient_id": str(patient.id),
                "patient_number": patient.patient_number,
                "name": patient.full_name,
                "status": patient.status,
                "assigned": patient.assigned,
                "completed": patient.completed,
                "overdue": patient.overdue,
                "submissions": patient.submissions_count,
                "completion_rate": (
                    round(patient.completed / patient.assigned * 100, 1)
                    if patient.assigned
                    else 0.0
                ),
            }
            for patient in rows
        ]

        if request.query_params.get("format") == "csv":
            return _csv_response(
                payload,
                filename="patient-activity.csv",
                headers=[
                    "patient_number",
                    "name",
                    "status",
                    "assigned",
                    "completed",
                    "overdue",
                    "submissions",
                    "completion_rate",
                ],
            )
        return Response({"results": payload})


@extend_schema(tags=["reports"], responses={200: dict})
class SubmissionReportView(_OrganizationReportView):
    """Submissions grouped by form and by day, with review turnaround."""

    def get(self, request: Request) -> Response:
        organization = self.organization
        start_date, end_date = _range(request)
        submissions = Submission.objects.filter(
            organization=organization, submitted_at__date__gte=start_date
        )

        by_form = list(
            submissions.values(form_name=F("form_version__template__name"))
            .annotate(count=Count("id"))
            .order_by("-count")
        )
        reviewed = submissions.filter(reviewed_at__isnull=False).annotate(
            turnaround=F("reviewed_at") - F("submitted_at")
        )
        average = reviewed.aggregate(value=Avg("turnaround"))["value"]

        payload = {
            "range": {"start": start_date, "end": end_date},
            "total": submissions.count(),
            "reviewed": reviewed.count(),
            "by_form": by_form,
            "average_review_hours": (round(average.total_seconds() / 3600, 1) if average else None),
        }

        if request.query_params.get("format") == "csv":
            return _csv_response(
                by_form, filename="submissions-by-form.csv", headers=["form_name", "count"]
            )
        return Response(payload)


def _csv_response(rows: list[dict], *, filename: str, headers: list[str]) -> HttpResponse:
    response = HttpResponse(content_type="text/csv")
    response["Content-Disposition"] = f'attachment; filename="{filename}"'
    writer = csv.DictWriter(response, fieldnames=headers, extrasaction="ignore")
    writer.writeheader()
    for row in rows:
        writer.writerow(row)
    return response
