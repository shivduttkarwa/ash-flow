"""Recurrence maths and idempotent assignment generation."""

from __future__ import annotations

from datetime import date, time, timedelta

from django.db import IntegrityError
from django.test import SimpleTestCase, TestCase
from django.utils import timezone

from apps.assignments.models import FormAssignment
from apps.common.tests.base import APITestCase
from apps.common.tests.factories import (
    make_form,
    make_organization,
    make_patient,
    make_staff,
)
from apps.common.utils import get_timezone
from apps.organizations.constants import MembershipRole
from apps.schedules.constants import PatientSelection, ScheduleFrequency, VersionPolicy
from apps.schedules.models import FormSchedule
from apps.schedules.recurrence import (
    add_months,
    clamp_day_of_month,
    first_on_or_after,
    iter_occurrences,
    period_key,
)
from apps.schedules.services import occurrence_due_at, run_all_due, run_schedule


class RecurrenceTests(SimpleTestCase):
    def test_first_on_or_after_finds_the_weekday(self):
        # 2026-08-19 is a Wednesday.
        self.assertEqual(first_on_or_after(date(2026, 8, 19), 0), date(2026, 8, 24))
        self.assertEqual(first_on_or_after(date(2026, 8, 24), 0), date(2026, 8, 24))

    def test_weekly_occurrences_land_on_the_chosen_day(self):
        occurrences = list(
            iter_occurrences(
                frequency=ScheduleFrequency.WEEKLY,
                start_date=date(2026, 8, 1),
                end_date=None,
                window_start=date(2026, 8, 1),
                window_end=date(2026, 8, 31),
                weekday=0,
            )
        )
        self.assertEqual(
            occurrences,
            [
                date(2026, 8, 3),
                date(2026, 8, 10),
                date(2026, 8, 17),
                date(2026, 8, 24),
                date(2026, 8, 31),
            ],
        )

    def test_biweekly_skips_a_week(self):
        occurrences = list(
            iter_occurrences(
                frequency=ScheduleFrequency.BIWEEKLY,
                start_date=date(2026, 8, 1),
                end_date=None,
                window_start=date(2026, 8, 1),
                window_end=date(2026, 9, 30),
                weekday=0,
            )
        )
        self.assertEqual(occurrences[:3], [date(2026, 8, 3), date(2026, 8, 17), date(2026, 8, 31)])

    def test_monthly_clamps_to_the_end_of_short_months(self):
        occurrences = list(
            iter_occurrences(
                frequency=ScheduleFrequency.MONTHLY,
                start_date=date(2026, 1, 31),
                end_date=None,
                window_start=date(2026, 1, 1),
                window_end=date(2026, 4, 30),
                day_of_month=31,
            )
        )
        self.assertEqual(
            occurrences,
            [date(2026, 1, 31), date(2026, 2, 28), date(2026, 3, 31), date(2026, 4, 30)],
        )

    def test_custom_interval(self):
        occurrences = list(
            iter_occurrences(
                frequency=ScheduleFrequency.CUSTOM,
                start_date=date(2026, 8, 1),
                end_date=None,
                window_start=date(2026, 8, 1),
                window_end=date(2026, 8, 20),
                interval_days=10,
            )
        )
        self.assertEqual(occurrences, [date(2026, 8, 1), date(2026, 8, 11)])

    def test_end_date_stops_generation(self):
        occurrences = list(
            iter_occurrences(
                frequency=ScheduleFrequency.WEEKLY,
                start_date=date(2026, 8, 1),
                end_date=date(2026, 8, 12),
                window_start=date(2026, 8, 1),
                window_end=date(2026, 8, 31),
                weekday=0,
            )
        )
        self.assertEqual(occurrences, [date(2026, 8, 3), date(2026, 8, 10)])

    def test_window_before_the_start_date_yields_nothing(self):
        self.assertEqual(
            list(
                iter_occurrences(
                    frequency=ScheduleFrequency.WEEKLY,
                    start_date=date(2026, 8, 1),
                    end_date=None,
                    window_start=date(2026, 7, 1),
                    window_end=date(2026, 7, 20),
                    weekday=0,
                )
            ),
            [],
        )

    def test_helpers(self):
        self.assertEqual(clamp_day_of_month(2026, 2, 31), date(2026, 2, 28))
        self.assertEqual(add_months(date(2026, 1, 31), 1, 31), date(2026, 2, 28))
        self.assertEqual(period_key(date(2026, 8, 24)), "2026-08-24")


class ScheduleGenerationTests(TestCase):
    def setUp(self):
        self.organization = make_organization(timezone="Australia/Melbourne")
        self.user, _ = make_staff(self.organization, role=MembershipRole.ADMIN)
        self.patients = [make_patient(self.organization) for _ in range(3)]
        self.template = make_form(self.organization, created_by=self.user)
        self.schedule = FormSchedule.objects.create(
            organization=self.organization,
            name="Weekly check",
            form_template=self.template,
            version_policy=VersionPolicy.LATEST_PUBLISHED,
            frequency=ScheduleFrequency.WEEKLY,
            weekday=timezone.now().weekday(),
            start_date=timezone.now().date() - timedelta(days=14),
            due_time=time(18, 0),
            lead_time_days=2,
            patient_selection=PatientSelection.SPECIFIC,
            created_by=self.user,
            notify_on_assign=False,
        )
        self.schedule.patients.set(self.patients)

    def test_running_the_schedule_creates_one_assignment_per_patient(self):
        result = run_schedule(self.schedule)
        self.assertEqual(result["created"], len(self.patients))
        self.assertEqual(FormAssignment.objects.count(), len(self.patients))

    def test_running_the_schedule_twice_creates_nothing_new(self):
        run_schedule(self.schedule)
        before = FormAssignment.objects.count()
        second = run_schedule(self.schedule)
        self.assertEqual(second["created"], 0)
        self.assertEqual(second["skipped"], len(self.patients))
        self.assertEqual(FormAssignment.objects.count(), before)

    def test_generated_assignments_carry_the_occurrence_key(self):
        run_schedule(self.schedule)
        assignment = FormAssignment.objects.first()
        self.assertEqual(assignment.schedule_id, self.schedule.id)
        self.assertTrue(assignment.period_key)
        self.assertIsNotNone(assignment.due_at)

    def test_due_time_respects_the_organization_timezone(self):
        occurrence = date(2026, 8, 24)
        due_at = occurrence_due_at(self.schedule, occurrence)
        local = due_at.astimezone(get_timezone("Australia/Melbourne"))
        self.assertEqual(local.hour, 18)
        self.assertEqual(local.date(), occurrence)

    def test_the_database_constraint_blocks_a_duplicate_occurrence(self):
        run_schedule(self.schedule)
        existing = FormAssignment.objects.first()
        with self.assertRaises(IntegrityError):
            FormAssignment.objects.create(
                organization=self.organization,
                patient=existing.patient,
                form_version=existing.form_version,
                form_template=existing.form_template,
                schedule=self.schedule,
                period_key=existing.period_key,
            )

    def test_an_inactive_schedule_is_skipped_by_the_beat_task(self):
        self.schedule.is_active = False
        self.schedule.save(update_fields=["is_active"])
        totals = run_all_due()
        self.assertEqual(totals["created"], 0)

    def test_a_schedule_without_a_published_version_is_skipped(self):
        from apps.forms.constants import FormVersionStatus
        from apps.forms.models import FormVersion

        FormVersion.objects.filter(template=self.template).update(status=FormVersionStatus.ARCHIVED)
        result = run_schedule(self.schedule)
        self.assertEqual(result["reason"], "no-published-version")

    def test_all_active_patients_selection_picks_up_new_patients(self):
        self.schedule.patient_selection = PatientSelection.ALL_ACTIVE
        self.schedule.save(update_fields=["patient_selection"])
        extra = make_patient(self.organization)
        result = run_schedule(self.schedule)
        self.assertEqual(result["created"], len(self.patients) + 1)
        self.assertTrue(FormAssignment.objects.filter(patient=extra).exists())


class ScheduleAPITests(APITestCase):
    def setUp(self):
        super().setUp()
        self.organization = make_organization()
        self.admin, _ = make_staff(self.organization, role=MembershipRole.ADMIN)
        self.patient = make_patient(self.organization)
        self.template = make_form(self.organization)

    def test_create_requires_a_weekday_for_weekly_schedules(self):
        self.login(self.admin)
        response = self.client.post(
            "/api/v1/schedules/",
            {
                "name": "Weekly",
                "form_template": str(self.template.id),
                "frequency": "WEEKLY",
                "start_date": str(timezone.now().date()),
                "due_time": "18:00",
            },
            format="json",
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn("weekday", response.data["error"]["fields"])

    def test_create_and_run_now(self):
        self.login(self.admin)
        created = self.client.post(
            "/api/v1/schedules/",
            {
                "name": "Weekly",
                "form_template": str(self.template.id),
                "frequency": "WEEKLY",
                "weekday": timezone.now().weekday(),
                "start_date": str(timezone.now().date() - timedelta(days=7)),
                "due_time": "18:00",
                "patient_selection": "SPECIFIC",
                "patient_ids": [str(self.patient.id)],
                "notify_on_assign": False,
            },
            format="json",
        )
        self.assertEqual(created.status_code, 201, created.data)
        self.assertEqual(created.data["patient_count"], 1)
        self.assertTrue(created.data["next_occurrences"])

        run = self.client.post(f"/api/v1/schedules/{created.data['id']}/run-now/", format="json")
        self.assertEqual(run.status_code, 200, run.data)
        self.assertEqual(run.data["created"], 1)

        again = self.client.post(f"/api/v1/schedules/{created.data['id']}/run-now/", format="json")
        self.assertEqual(again.data["created"], 0)
