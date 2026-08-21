"""Assignment creation, duplicate protection and the state machine."""

from __future__ import annotations

from datetime import timedelta

from django.test import TestCase
from django.utils import timezone

from apps.assignments.constants import AssignmentStatus, can_transition
from apps.assignments.models import FormAssignment
from apps.assignments.services import (
    cancel_assignment,
    create_assignment,
    expire_stale,
    mark_overdue,
    send_reminders,
)
from apps.common.exceptions import ConflictError, FormValidationError, InvalidStateTransition
from apps.common.tests.base import APITestCase
from apps.common.tests.factories import (
    make_access,
    make_form,
    make_organization,
    make_patient,
    make_staff,
    simple_schema,
)
from apps.forms.services import create_template
from apps.notifications.constants import NotificationType
from apps.notifications.models import Notification
from apps.organizations.constants import MembershipRole
from apps.patients.constants import PatientStatus


class AssignmentCreationTests(TestCase):
    def setUp(self):
        self.organization = make_organization()
        self.user, _ = make_staff(self.organization, role=MembershipRole.STAFF)
        self.patient = make_patient(self.organization)
        self.template = make_form(self.organization, created_by=self.user)
        self.version = self.template.current_version

    def test_creating_an_assignment_sets_the_denormalised_template(self):
        assignment = create_assignment(
            organization=self.organization,
            patient=self.patient,
            form_version=self.version,
            due_at=timezone.now() + timedelta(days=2),
            assigned_by=self.user,
            send_notification=False,
        )
        self.assertEqual(assignment.form_template_id, self.template.id)
        self.assertEqual(assignment.status, AssignmentStatus.PENDING)

    def test_a_duplicate_open_assignment_is_blocked(self):
        create_assignment(
            organization=self.organization,
            patient=self.patient,
            form_version=self.version,
            assigned_by=self.user,
            send_notification=False,
        )
        with self.assertRaises(ConflictError) as ctx:
            create_assignment(
                organization=self.organization,
                patient=self.patient,
                form_version=self.version,
                assigned_by=self.user,
                send_notification=False,
            )
        self.assertEqual(ctx.exception.error_code, "DUPLICATE_ASSIGNMENT")

    def test_a_duplicate_can_be_created_deliberately(self):
        create_assignment(
            organization=self.organization,
            patient=self.patient,
            form_version=self.version,
            send_notification=False,
        )
        second = create_assignment(
            organization=self.organization,
            patient=self.patient,
            form_version=self.version,
            allow_duplicate=True,
            send_notification=False,
        )
        self.assertIsNotNone(second.pk)

    def test_a_cancelled_assignment_does_not_block_a_new_one(self):
        first = create_assignment(
            organization=self.organization,
            patient=self.patient,
            form_version=self.version,
            send_notification=False,
        )
        cancel_assignment(assignment=first, user=self.user, reason="Wrong form")
        second = create_assignment(
            organization=self.organization,
            patient=self.patient,
            form_version=self.version,
            send_notification=False,
        )
        self.assertIsNotNone(second.pk)

    def test_an_unpublished_version_cannot_be_assigned(self):
        draft_template = create_template(
            organization=self.organization,
            name="Draft only",
            created_by=self.user,
            schema=simple_schema(),
        )
        with self.assertRaises(FormValidationError):
            create_assignment(
                organization=self.organization,
                patient=self.patient,
                form_version=draft_template.draft_version,
                send_notification=False,
            )

    def test_an_archived_patient_cannot_be_assigned(self):
        self.patient.status = PatientStatus.ARCHIVED
        self.patient.save(update_fields=["status"])
        with self.assertRaises(FormValidationError):
            create_assignment(
                organization=self.organization,
                patient=self.patient,
                form_version=self.version,
                send_notification=False,
            )

    def test_a_patient_from_another_organization_cannot_be_assigned(self):
        other_patient = make_patient(make_organization())
        with self.assertRaises(FormValidationError):
            create_assignment(
                organization=self.organization,
                patient=other_patient,
                form_version=self.version,
                send_notification=False,
            )

    def test_expiry_must_be_after_the_due_date(self):
        now = timezone.now()
        with self.assertRaises(FormValidationError):
            create_assignment(
                organization=self.organization,
                patient=self.patient,
                form_version=self.version,
                due_at=now + timedelta(days=3),
                expires_at=now + timedelta(days=1),
                send_notification=False,
            )

    def test_assigning_notifies_the_patient(self):
        make_access(self.patient)
        create_assignment(
            organization=self.organization,
            patient=self.patient,
            form_version=self.version,
            due_at=timezone.now() + timedelta(days=2),
            send_notification=True,
        )
        notifications = Notification.objects.filter(
            recipient_patient=self.patient, notification_type=NotificationType.FORM_ASSIGNED
        )
        self.assertTrue(notifications.exists())
        self.assertTrue(any("/portal/resume/" in n.action_url for n in notifications))


class StateMachineTests(TestCase):
    def setUp(self):
        self.organization = make_organization()
        self.patient = make_patient(self.organization)
        self.template = make_form(self.organization)
        self.assignment = create_assignment(
            organization=self.organization,
            patient=self.patient,
            form_version=self.template.current_version,
            due_at=timezone.now() + timedelta(days=1),
            send_notification=False,
        )

    def test_allowed_and_forbidden_transitions(self):
        self.assertTrue(can_transition(AssignmentStatus.PENDING, AssignmentStatus.IN_PROGRESS))
        self.assertTrue(can_transition(AssignmentStatus.SUBMITTED, AssignmentStatus.REVIEWED))
        self.assertFalse(can_transition(AssignmentStatus.CANCELLED, AssignmentStatus.PENDING))
        self.assertFalse(can_transition(AssignmentStatus.REVIEWED, AssignmentStatus.SUBMITTED))

    def test_invalid_transition_raises(self):
        self.assignment.status = AssignmentStatus.CANCELLED
        with self.assertRaises(InvalidStateTransition):
            self.assignment.transition_to(AssignmentStatus.PENDING)

    def test_cancelling_twice_is_rejected(self):
        cancel_assignment(assignment=self.assignment, reason="No longer needed")
        with self.assertRaises(ConflictError):
            cancel_assignment(assignment=self.assignment, reason="Again")

    def test_overdue_sweep_marks_and_notifies_once(self):
        make_access(self.patient)
        FormAssignment.objects.filter(pk=self.assignment.pk).update(
            due_at=timezone.now() - timedelta(hours=2)
        )
        self.assertEqual(mark_overdue(), 1)
        self.assignment.refresh_from_db()
        self.assertEqual(self.assignment.status, AssignmentStatus.OVERDUE)
        self.assertIsNotNone(self.assignment.overdue_notified_at)

        # Running again finds nothing new to do.
        self.assertEqual(mark_overdue(), 0)

    def test_expiry_sweep_closes_the_window(self):
        FormAssignment.objects.filter(pk=self.assignment.pk).update(
            expires_at=timezone.now() - timedelta(minutes=1)
        )
        self.assertEqual(expire_stale(), 1)
        self.assignment.refresh_from_db()
        self.assertEqual(self.assignment.status, AssignmentStatus.EXPIRED)
        self.assertFalse(self.assignment.can_accept_submission())

    def test_reminders_are_sent_once_inside_the_window(self):
        make_access(self.patient)
        FormAssignment.objects.filter(pk=self.assignment.pk).update(
            due_at=timezone.now() + timedelta(hours=6)
        )
        self.assertEqual(send_reminders(), 1)
        self.assertEqual(send_reminders(), 0)
        self.assertTrue(
            Notification.objects.filter(
                recipient_patient=self.patient,
                notification_type=NotificationType.FORM_REMINDER,
            ).exists()
        )

    def test_reminders_are_not_sent_too_early(self):
        FormAssignment.objects.filter(pk=self.assignment.pk).update(
            due_at=timezone.now() + timedelta(days=10)
        )
        self.assertEqual(send_reminders(), 0)


class AssignmentAPITests(APITestCase):
    def setUp(self):
        super().setUp()
        self.organization = make_organization()
        self.staff, _ = make_staff(self.organization, role=MembershipRole.STAFF)
        self.patients = [make_patient(self.organization) for _ in range(3)]
        self.template = make_form(self.organization)
        self.version = self.template.current_version

    def test_bulk_assign_reports_created_and_skipped(self):
        self.login(self.staff)
        due = (timezone.now() + timedelta(days=2)).isoformat()
        first = self.client.post(
            "/api/v1/assignments/",
            {
                "patient_ids": [str(p.id) for p in self.patients],
                "form_version_id": str(self.version.id),
                "due_at": due,
                "send_notification": False,
            },
            format="json",
        )
        self.assertEqual(first.status_code, 201, first.data)
        self.assertEqual(first.data["created_count"], 3)

        second = self.client.post(
            "/api/v1/assignments/",
            {
                "patient_ids": [str(p.id) for p in self.patients],
                "form_version_id": str(self.version.id),
                "due_at": due,
                "send_notification": False,
            },
            format="json",
        )
        self.assertEqual(second.data["created_count"], 0)
        self.assertEqual(second.data["skipped_count"], 3)

    def test_filters_by_status_and_overdue(self):
        self.login(self.staff)
        assignment = create_assignment(
            organization=self.organization,
            patient=self.patients[0],
            form_version=self.version,
            due_at=timezone.now() - timedelta(days=1),
            send_notification=False,
        )
        overdue = self.client.get("/api/v1/assignments/?overdue=true")
        self.assertEqual(overdue.data["pagination"]["count"], 1)
        self.assertEqual(overdue.data["results"][0]["id"], str(assignment.id))

        none_pending = self.client.get("/api/v1/assignments/?status=SUBMITTED")
        self.assertEqual(none_pending.data["pagination"]["count"], 0)

    def test_due_date_can_be_changed_while_open(self):
        assignment = create_assignment(
            organization=self.organization,
            patient=self.patients[0],
            form_version=self.version,
            due_at=timezone.now() + timedelta(days=1),
            send_notification=False,
        )
        self.login(self.staff)
        new_due = (timezone.now() + timedelta(days=5)).isoformat()
        response = self.client.patch(
            f"/api/v1/assignments/{assignment.id}/",
            {"due_at": new_due, "priority": "HIGH"},
            format="json",
        )
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["priority"], "HIGH")

    def test_cancel_endpoint(self):
        assignment = create_assignment(
            organization=self.organization,
            patient=self.patients[0],
            form_version=self.version,
            send_notification=False,
        )
        self.login(self.staff)
        response = self.client.post(
            f"/api/v1/assignments/{assignment.id}/cancel/",
            {"reason": "Duplicate"},
            format="json",
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["status"], "CANCELLED")
