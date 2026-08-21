"""Draft autosave, submission, review and reopen."""

from __future__ import annotations

from datetime import timedelta

from django.test import TestCase
from django.utils import timezone

from apps.assignments.constants import AssignmentStatus
from apps.assignments.models import FormAssignment
from apps.common.exceptions import ConflictError, FormValidationError
from apps.common.tests.base import APITestCase
from apps.common.tests.factories import (
    full_answers,
    make_assignment,
    make_form,
    make_organization,
    make_patient,
    make_staff,
)
from apps.notifications.constants import NotificationType
from apps.notifications.models import Notification
from apps.organizations.constants import MembershipRole
from apps.submissions.constants import SubmissionStatus
from apps.submissions.models import Submission, SubmissionDraft
from apps.submissions.services import compare, reopen, review, save_draft, submit


class DraftTests(TestCase):
    def setUp(self):
        self.organization = make_organization()
        self.patient = make_patient(self.organization)
        self.template = make_form(self.organization)
        self.assignment = make_assignment(
            self.organization, self.patient, self.template.current_version
        )

    def test_saving_a_draft_moves_the_assignment_to_in_progress(self):
        save_draft(assignment=self.assignment, answers={"weight": 70}, current_section=0)
        self.assignment.refresh_from_db()
        self.assertEqual(self.assignment.status, AssignmentStatus.IN_PROGRESS)
        self.assertIsNotNone(self.assignment.started_at)

    def test_drafts_are_resumable_and_accumulate_a_save_count(self):
        save_draft(assignment=self.assignment, answers={"weight": 70})
        save_draft(assignment=self.assignment, answers={"weight": 71.5}, current_section=1)
        draft = SubmissionDraft.objects.get(assignment=self.assignment)
        self.assertEqual(draft.answers["weight"], 71.5)
        self.assertEqual(draft.current_section, 1)
        self.assertEqual(draft.save_count, 2)

    def test_drafts_accept_partial_and_invalid_values(self):
        save_draft(assignment=self.assignment, answers={"weight": "7", "blood_pressure": "13"})
        draft = SubmissionDraft.objects.get(assignment=self.assignment)
        self.assertEqual(draft.answers["weight"], "7")

    def test_drafts_drop_keys_that_are_not_in_the_form(self):
        save_draft(assignment=self.assignment, answers={"weight": 70, "evil": "x"})
        draft = SubmissionDraft.objects.get(assignment=self.assignment)
        self.assertNotIn("evil", draft.answers)

    def test_a_closed_assignment_rejects_draft_saves(self):
        FormAssignment.objects.filter(pk=self.assignment.pk).update(
            status=AssignmentStatus.CANCELLED
        )
        self.assignment.refresh_from_db()
        with self.assertRaises(ConflictError):
            save_draft(assignment=self.assignment, answers={"weight": 70})


class SubmitTests(TestCase):
    def setUp(self):
        self.organization = make_organization()
        self.patient = make_patient(self.organization)
        self.reviewer, _ = make_staff(self.organization, role=MembershipRole.REVIEWER)
        self.template = make_form(self.organization)
        self.assignment = make_assignment(
            self.organization, self.patient, self.template.current_version
        )

    def test_submitting_stores_answers_and_closes_the_assignment(self):
        submission = submit(assignment=self.assignment, answers=full_answers())
        self.assignment.refresh_from_db()

        self.assertEqual(submission.revision, 1)
        self.assertTrue(submission.is_current)
        self.assertEqual(submission.status, SubmissionStatus.SUBMITTED)
        self.assertEqual(submission.answers["weight"], 72.5)
        self.assertEqual(submission.form_version_id, self.template.current_version.id)
        self.assertEqual(self.assignment.status, AssignmentStatus.SUBMITTED)
        self.assertIsNotNone(self.assignment.submitted_at)

    def test_submitting_deletes_the_draft(self):
        save_draft(assignment=self.assignment, answers={"weight": 70})
        submit(assignment=self.assignment, answers=full_answers())
        self.assertFalse(SubmissionDraft.objects.filter(assignment=self.assignment).exists())

    def test_invalid_answers_are_rejected_and_nothing_is_written(self):
        answers = full_answers()
        answers["weight"] = 5000
        with self.assertRaises(FormValidationError) as ctx:
            submit(assignment=self.assignment, answers=answers)
        self.assertIn("weight", ctx.exception.fields)
        self.assertEqual(Submission.objects.count(), 0)
        self.assignment.refresh_from_db()
        self.assertNotEqual(self.assignment.status, AssignmentStatus.SUBMITTED)

    def test_hidden_conditional_answers_are_not_stored(self):
        answers = full_answers()
        answers["taking_medication"] = False
        answers["medication_name"] = "Should be dropped"
        submission = submit(assignment=self.assignment, answers=answers)
        self.assertNotIn("medication_name", submission.answers)

    def test_a_second_submit_on_the_same_assignment_is_rejected(self):
        submit(assignment=self.assignment, answers=full_answers())
        self.assignment.refresh_from_db()
        with self.assertRaises(ConflictError):
            submit(assignment=self.assignment, answers=full_answers())

    def test_an_expired_assignment_cannot_be_submitted(self):
        FormAssignment.objects.filter(pk=self.assignment.pk).update(
            expires_at=timezone.now() - timedelta(minutes=1)
        )
        self.assignment.refresh_from_db()
        with self.assertRaises(ConflictError):
            submit(assignment=self.assignment, answers=full_answers())

    def test_submitting_notifies_reviewers_not_patients(self):
        submit(assignment=self.assignment, answers=full_answers())
        staff_notifications = Notification.objects.filter(
            recipient_user=self.reviewer,
            notification_type=NotificationType.SUBMISSION_RECEIVED,
        )
        self.assertTrue(staff_notifications.exists())
        self.assertFalse(
            Notification.objects.filter(
                recipient_patient=self.patient,
                notification_type=NotificationType.SUBMISSION_RECEIVED,
            ).exists()
        )

    def test_submissions_keep_the_version_they_were_answered_against(self):
        from apps.forms.services import create_draft_version, publish_version

        submission = submit(assignment=self.assignment, answers=full_answers())
        original_schema = dict(submission.form_version.schema)

        draft = create_draft_version(template=self.template)
        publish_version(version=draft)

        submission.refresh_from_db()
        self.assertEqual(submission.form_version.schema, original_schema)
        self.assertEqual(submission.form_version.version, 1)


class ReviewTests(TestCase):
    def setUp(self):
        self.organization = make_organization()
        self.patient = make_patient(self.organization)
        self.reviewer, _ = make_staff(self.organization, role=MembershipRole.REVIEWER)
        self.template = make_form(self.organization)
        self.assignment = make_assignment(
            self.organization, self.patient, self.template.current_version
        )
        self.submission = submit(assignment=self.assignment, answers=full_answers())

    def test_reviewing_records_who_and_when(self):
        review(submission=self.submission, user=self.reviewer, notes="Looks stable.")
        self.submission.refresh_from_db()
        self.assignment.refresh_from_db()

        self.assertEqual(self.submission.status, SubmissionStatus.REVIEWED)
        self.assertEqual(self.submission.reviewed_by, self.reviewer)
        self.assertIsNotNone(self.submission.reviewed_at)
        self.assertEqual(self.assignment.status, AssignmentStatus.REVIEWED)

    def test_reviewing_twice_is_rejected(self):
        review(submission=self.submission, user=self.reviewer)
        with self.assertRaises(ConflictError):
            review(submission=self.submission, user=self.reviewer)

    def test_reviewing_notifies_the_patient(self):
        review(submission=self.submission, user=self.reviewer)
        self.assertTrue(
            Notification.objects.filter(
                recipient_patient=self.patient,
                notification_type=NotificationType.SUBMISSION_REVIEWED,
            ).exists()
        )

    def test_reopening_returns_the_form_to_the_patient_with_a_prefilled_draft(self):
        review(submission=self.submission, user=self.reviewer)
        reopen(submission=self.submission, user=self.reviewer, reason="Please recheck the weight.")

        self.assignment.refresh_from_db()
        self.assertEqual(self.assignment.status, AssignmentStatus.REOPENED)
        self.assertEqual(self.assignment.reopen_count, 1)

        draft = SubmissionDraft.objects.get(assignment=self.assignment)
        self.assertEqual(draft.answers["weight"], 72.5)

    def test_resubmitting_creates_a_new_revision_and_keeps_the_original(self):
        reopen(submission=self.submission, user=self.reviewer, reason="Recheck")
        self.assignment.refresh_from_db()

        answers = full_answers()
        answers["weight"] = 73.9
        second = submit(assignment=self.assignment, answers=answers)

        self.submission.refresh_from_db()
        self.assertEqual(second.revision, 2)
        self.assertTrue(second.is_current)
        self.assertFalse(self.submission.is_current)
        self.assertEqual(self.submission.status, SubmissionStatus.SUPERSEDED)
        self.assertEqual(self.submission.answers["weight"], 72.5)
        self.assertEqual(Submission.objects.filter(assignment=self.assignment).count(), 2)

    def test_reopening_notifies_the_patient_with_the_reason(self):
        reopen(submission=self.submission, user=self.reviewer, reason="Recheck the reading")
        notification = Notification.objects.filter(
            recipient_patient=self.patient,
            notification_type=NotificationType.SUBMISSION_REOPENED,
        ).first()
        self.assertIsNotNone(notification)
        self.assertIn("Recheck the reading", notification.body)


class CompareTests(TestCase):
    def test_compare_aligns_answers_by_field_key(self):
        organization = make_organization()
        patient = make_patient(organization)
        template = make_form(organization)
        submissions = []
        for weight in (80.0, 79.2, 78.4):
            assignment = make_assignment(organization, patient, template.current_version)
            answers = full_answers()
            answers["weight"] = weight
            submissions.append(submit(assignment=assignment, answers=answers))

        result = compare(submissions)
        self.assertEqual(len(result["submissions"]), 3)
        weight_row = next(row for row in result["fields"] if row["key"] == "weight")
        self.assertEqual(weight_row["values"], [80.0, 79.2, 78.4])
        self.assertEqual(weight_row["unit"], "kg")


class SubmissionAPITests(APITestCase):
    def setUp(self):
        super().setUp()
        self.organization = make_organization()
        self.reviewer, _ = make_staff(self.organization, role=MembershipRole.REVIEWER)
        self.patient = make_patient(self.organization)
        self.template = make_form(self.organization)
        self.assignment = make_assignment(
            self.organization, self.patient, self.template.current_version
        )
        self.submission = submit(assignment=self.assignment, answers=full_answers())

    def test_inbox_lists_and_filters(self):
        self.login(self.reviewer)
        listing = self.client.get("/api/v1/submissions/?awaiting_review=true")
        self.assertEqual(listing.status_code, 200)
        self.assertEqual(listing.data["pagination"]["count"], 1)
        self.assertEqual(listing.data["results"][0]["patient_name"], self.patient.full_name)

    def test_detail_includes_the_schema_used(self):
        self.login(self.reviewer)
        response = self.client.get(f"/api/v1/submissions/{self.submission.id}/")
        self.assertEqual(response.status_code, 200)
        self.assertIn("sections", response.data["form_schema"])
        self.assertEqual(response.data["answers"]["blood_pressure"], "130/85")

    def test_review_and_reopen_endpoints(self):
        self.login(self.reviewer)
        reviewed = self.client.post(
            f"/api/v1/submissions/{self.submission.id}/review/",
            {"notes": "All good."},
            format="json",
        )
        self.assertEqual(reviewed.status_code, 200, reviewed.data)
        self.assertEqual(reviewed.data["status"], "REVIEWED")

        reopened = self.client.post(
            f"/api/v1/submissions/{self.submission.id}/reopen/",
            {"reason": "One more check"},
            format="json",
        )
        self.assertEqual(reopened.status_code, 200, reopened.data)
        self.assertEqual(reopened.data["reopen_reason"], "One more check")

    def test_compare_endpoint_rejects_mixed_patients(self):
        other_patient = make_patient(self.organization)
        other_assignment = make_assignment(
            self.organization, other_patient, self.template.current_version
        )
        other = submit(assignment=other_assignment, answers=full_answers())

        self.login(self.reviewer)
        response = self.client.get(
            f"/api/v1/submissions/compare/?ids={self.submission.id},{other.id}"
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn("ids", response.data["error"]["fields"])
