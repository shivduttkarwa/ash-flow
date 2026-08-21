"""End-to-end acceptance test.

Walks the complete product story through the public API, in order, with no shortcuts
through the service layer except where the test is standing in for Celery Beat:

    organization -> staff -> patient -> form -> publish -> assign -> secure access ->
    OTP -> draft -> resume -> submit -> review -> reopen -> resubmit -> schedule ->
    reminder -> compare -> version integrity
"""

from __future__ import annotations

import copy
from datetime import timedelta

from django.utils import timezone

from apps.assignments.constants import AssignmentStatus
from apps.assignments.models import FormAssignment
from apps.assignments.services import send_reminders
from apps.common.tests.base import APITestCase
from apps.common.tests.factories import make_user
from apps.notifications.constants import NotificationType
from apps.notifications.models import Notification
from apps.organizations.constants import MembershipRole
from apps.organizations.services import create_organization
from apps.schedules.tasks import materialise_due_schedules
from apps.submissions.models import Submission

WEEKLY_SCHEMA = {
    "sections": [
        {
            "key": "measurements",
            "title": "Measurements",
            "description": "Take these readings before you start.",
            "fields": [
                {
                    "key": "weight",
                    "type": "decimal",
                    "label": "Weight",
                    "unit": "kg",
                    "required": True,
                    "validation": {"min": 20, "max": 300},
                },
                {
                    "key": "blood_pressure",
                    "type": "text",
                    "label": "Blood pressure",
                    "required": True,
                    "placeholder": "130/85",
                    "validation": {"pattern": r"^\d{2,3}/\d{2,3}$"},
                },
            ],
        },
        {
            "key": "wellbeing",
            "title": "Wellbeing",
            "description": "",
            "fields": [
                {
                    "key": "feeling",
                    "type": "radio",
                    "label": "How have you been feeling?",
                    "required": True,
                    "options": [
                        {"value": "good", "label": "Good"},
                        {"value": "ok", "label": "About the same"},
                        {"value": "poor", "label": "Not great"},
                    ],
                },
                {
                    "key": "taking_medication",
                    "type": "yes_no",
                    "label": "Are you taking medication?",
                    "required": True,
                },
                {
                    "key": "medication_name",
                    "type": "text",
                    "label": "Medication name",
                    "required": True,
                    "visibility": {
                        "match": "all",
                        "conditions": [
                            {"field": "taking_medication", "operator": "equals", "value": True}
                        ],
                    },
                },
            ],
        },
    ]
}


class AcceptanceScenarioTests(APITestCase):
    def test_the_whole_workflow(self):
        # 1-2. Organization and owner.
        owner = make_user(email="owner@acceptance.test", first_name="Olivia", last_name="Barnes")
        organization = create_organization(
            name="Acceptance Clinic", owner=owner, timezone_name="Australia/Melbourne"
        )
        self.assertEqual(organization.timezone, "Australia/Melbourne")

        # 3. Owner signs in.
        session = self.login(owner)
        self.assertEqual(session.data["role"], MembershipRole.OWNER)
        self.assertTrue(session.data["capabilities"]["publish_forms"])

        # 4. Owner adds a staff member.
        staff_response = self.client.post(
            "/api/v1/members/",
            {
                "email": "sara@acceptance.test",
                "first_name": "Sara",
                "last_name": "Whitfield",
                "role": "STAFF",
                "title": "Care coordinator",
            },
            format="json",
        )
        self.assertEqual(staff_response.status_code, 201, staff_response.data)
        self.assertEqual(staff_response.data["role"], "STAFF")

        # 5. Create the patient.
        patient_response = self.client.post(
            "/api/v1/patients/",
            {
                "first_name": "John",
                "last_name": "Doe",
                "email": "john.doe@acceptance.test",
                "phone": "+61 400 111 222",
                "date_of_birth": "1968-04-12",
            },
            format="json",
        )
        self.assertEqual(patient_response.status_code, 201, patient_response.data)
        patient_id = patient_response.data["id"]
        self.assertEqual(patient_response.data["patient_number"], "P-00001")

        # 6-8. Build the form, including the conditional medication question.
        form_response = self.client.post(
            "/api/v1/forms/",
            {"name": "Weekly Health Check", "description": "A short weekly check-in."},
            format="json",
        )
        self.assertEqual(form_response.status_code, 201, form_response.data)
        form_id = form_response.data["id"]
        draft_id = form_response.data["draft_version"]["id"]

        schema_response = self.client.put(
            f"/api/v1/form-versions/{draft_id}/schema/",
            {"schema": WEEKLY_SCHEMA, "change_note": "First version"},
            format="json",
        )
        self.assertEqual(schema_response.status_code, 200, schema_response.data)
        self.assertEqual(schema_response.data["summary"]["questions"], 5)

        # 9. Preview reads the very same stored schema the patient will be shown.
        preview = self.client.get(f"/api/v1/form-versions/{draft_id}/")
        self.assertEqual(preview.data["schema"], schema_response.data["schema"])

        # 10. Publish version 1.
        published = self.client.post(f"/api/v1/forms/{form_id}/publish/", format="json")
        self.assertEqual(published.status_code, 200, published.data)
        self.assertEqual(published.data["version"], 1)
        version_one_id = published.data["id"]
        version_one_schema = copy.deepcopy(published.data["schema"])

        # 11. Assign it to John, due in three days.
        due_at = timezone.now() + timedelta(days=3)
        assignment_response = self.client.post(
            "/api/v1/assignments/",
            {
                "patient_ids": [patient_id],
                "form_version_id": version_one_id,
                "due_at": due_at.isoformat(),
                "instructions": "Please complete before your Friday call.",
                "send_notification": False,
            },
            format="json",
        )
        self.assertEqual(assignment_response.status_code, 201, assignment_response.data)
        assignment_id = assignment_response.data["created"][0]["id"]

        # 12. Generate secure patient access. The raw link is shown exactly once.
        access_response = self.client.post(
            f"/api/v1/patients/{patient_id}/access/create/",
            {"send_invitation": True},
            format="json",
        )
        self.assertEqual(access_response.status_code, 201, access_response.data)
        access_url = access_response.data["access_url"]
        raw_token = access_url.rsplit("/", 1)[-1]
        self.assertTrue(
            Notification.objects.filter(
                notification_type=NotificationType.ACCESS_INVITATION
            ).exists()
        )

        # The staff session must not interfere with the portal session.
        self.logout()

        # 13-14. Patient opens the link and passes the one-time code.
        confirm = self.patient_login(raw_token)
        self.assertEqual(confirm.data["patient"]["full_name"], "John Doe")

        # 15. Patient dashboard shows the pending form.
        dashboard = self.client.get("/api/v1/patient/dashboard/")
        self.assertEqual(dashboard.status_code, 200)
        self.assertEqual(dashboard.data["counts"]["pending"], 1)
        self.assertEqual(dashboard.data["pending"][0]["form_name"], "Weekly Health Check")

        # 16. Patient opens the form and receives the exact published schema.
        detail = self.client.get(f"/api/v1/patient/assignments/{assignment_id}/")
        self.assertEqual(detail.status_code, 200)
        self.assertEqual(detail.data["form"]["schema"], version_one_schema)
        self.assertTrue(detail.data["can_submit"])
        self.assertIsNone(detail.data["draft"])

        # 17-18. Patient fills half the form; the draft autosaves.
        draft_save = self.client.put(
            f"/api/v1/patient/assignments/{assignment_id}/draft/",
            {"answers": {"weight": 82.4, "blood_pressure": "128/82"}, "current_section": 0},
            format="json",
        )
        self.assertEqual(draft_save.status_code, 200, draft_save.data)
        self.assertEqual(draft_save.data["save_count"], 1)

        assignment = FormAssignment.objects.get(id=assignment_id)
        self.assertEqual(assignment.status, AssignmentStatus.IN_PROGRESS)

        # 19-21. Patient leaves and comes back: the draft is still there.
        self.client.post("/api/v1/patient/logout/", format="json")
        self.assertEqual(self.client.get("/api/v1/patient/dashboard/").status_code, 401)

        self.patient_login(raw_token)
        resumed = self.client.get(f"/api/v1/patient/assignments/{assignment_id}/")
        self.assertEqual(resumed.data["draft"]["answers"]["weight"], 82.4)
        self.assertEqual(resumed.data["draft"]["current_section"], 0)

        # 22. An incomplete submit is refused, with the missing fields named.
        incomplete = self.client.post(
            f"/api/v1/patient/assignments/{assignment_id}/submit/",
            {"answers": {"weight": 82.4, "blood_pressure": "128/82"}},
            format="json",
        )
        self.assertEqual(incomplete.status_code, 400)
        self.assertIn("feeling", incomplete.data["error"]["fields"])
        self.assertIn("taking_medication", incomplete.data["error"]["fields"])

        # 23-25. Patient completes and submits.
        submitted = self.client.post(
            f"/api/v1/patient/assignments/{assignment_id}/submit/",
            {
                "answers": {
                    "weight": 82.4,
                    "blood_pressure": "128/82",
                    "feeling": "good",
                    "taking_medication": True,
                    "medication_name": "Perindopril 5mg",
                }
            },
            format="json",
        )
        self.assertEqual(submitted.status_code, 201, submitted.data)
        submission_id = submitted.data["id"]
        self.assertEqual(submitted.data["revision"], 1)

        # 26. The assignment is now submitted.
        assignment.refresh_from_db()
        self.assertEqual(assignment.status, AssignmentStatus.SUBMITTED)
        self.assertIsNotNone(assignment.submitted_at)

        # 27. Staff were notified.
        self.assertTrue(
            Notification.objects.filter(
                recipient_user=owner, notification_type=NotificationType.SUBMISSION_RECEIVED
            ).exists()
        )

        self.client.post("/api/v1/patient/logout/", format="json")

        # 28-30. Staff open and review the submission.
        self.login(owner)
        inbox = self.client.get("/api/v1/submissions/?awaiting_review=true")
        self.assertEqual(inbox.data["pagination"]["count"], 1)

        opened = self.client.get(f"/api/v1/submissions/{submission_id}/")
        self.assertEqual(opened.status_code, 200)
        self.assertEqual(opened.data["answers"]["medication_name"], "Perindopril 5mg")
        self.assertEqual(opened.data["form_schema"], version_one_schema)

        reviewed = self.client.post(
            f"/api/v1/submissions/{submission_id}/review/",
            {"notes": "Stable. Continue current plan."},
            format="json",
        )
        self.assertEqual(reviewed.status_code, 200, reviewed.data)
        self.assertEqual(reviewed.data["status"], "REVIEWED")

        # 31. It shows up in the patient's history.
        timeline = self.client.get(f"/api/v1/patients/{patient_id}/timeline/")
        self.assertEqual(len(timeline.data["submissions"]), 1)
        self.assertEqual(timeline.data["submissions"][0]["status"], "REVIEWED")

        # 32-33. A weekly schedule generates the next assignment.
        schedule_response = self.client.post(
            "/api/v1/schedules/",
            {
                "name": "Weekly health check",
                "form_template": form_id,
                "frequency": "WEEKLY",
                "weekday": timezone.now().weekday(),
                "start_date": str((timezone.now() - timedelta(days=7)).date()),
                "due_time": "18:00",
                "lead_time_days": 2,
                "patient_selection": "SPECIFIC",
                "patient_ids": [patient_id],
                "reminder_hours_before": 24,
                "notify_on_assign": True,
            },
            format="json",
        )
        self.assertEqual(schedule_response.status_code, 201, schedule_response.data)

        before = FormAssignment.objects.count()
        materialise_due_schedules()
        self.assertEqual(FormAssignment.objects.count(), before + 1)

        # The scheduler is idempotent: a second run creates nothing.
        materialise_due_schedules()
        self.assertEqual(FormAssignment.objects.count(), before + 1)

        next_assignment = FormAssignment.objects.exclude(id=assignment_id).get()
        self.assertIsNotNone(next_assignment.schedule_id)
        self.assertTrue(next_assignment.period_key)

        # 34. A reminder goes out inside the reminder window.
        FormAssignment.objects.filter(pk=next_assignment.pk).update(
            due_at=timezone.now() + timedelta(hours=6), reminder_sent_at=None
        )
        self.assertEqual(send_reminders(), 1)
        self.assertTrue(
            Notification.objects.filter(notification_type=NotificationType.FORM_REMINDER).exists()
        )

        # 35. Patient completes next week's form.
        self.logout()
        self.patient_login(raw_token)
        second = self.client.post(
            f"/api/v1/patient/assignments/{next_assignment.id}/submit/",
            {
                "answers": {
                    "weight": 81.1,
                    "blood_pressure": "126/80",
                    "feeling": "good",
                    "taking_medication": True,
                    "medication_name": "Perindopril 5mg",
                }
            },
            format="json",
        )
        self.assertEqual(second.status_code, 201, second.data)
        second_id = second.data["id"]
        self.client.post("/api/v1/patient/logout/", format="json")

        # 36. Staff compare the two submissions side by side.
        self.login(owner)
        comparison = self.client.get(
            f"/api/v1/submissions/compare/?ids={submission_id},{second_id}"
        )
        self.assertEqual(comparison.status_code, 200, comparison.data)
        weight_row = next(row for row in comparison.data["fields"] if row["key"] == "weight")
        self.assertEqual(weight_row["values"], [82.4, 81.1])

        # 37. Reopening sends the form back without destroying history.
        reopened = self.client.post(
            f"/api/v1/submissions/{second_id}/reopen/",
            {"reason": "Please confirm the blood pressure reading."},
            format="json",
        )
        self.assertEqual(reopened.status_code, 200, reopened.data)
        next_assignment.refresh_from_db()
        self.assertEqual(next_assignment.status, AssignmentStatus.REOPENED)

        self.logout()
        self.patient_login(raw_token)
        reopened_detail = self.client.get(f"/api/v1/patient/assignments/{next_assignment.id}/")
        self.assertEqual(
            reopened_detail.data["reopen_reason"],
            "Please confirm the blood pressure reading.",
        )
        self.assertEqual(reopened_detail.data["draft"]["answers"]["weight"], 81.1)

        corrected = self.client.post(
            f"/api/v1/patient/assignments/{next_assignment.id}/submit/",
            {
                "answers": {
                    "weight": 81.1,
                    "blood_pressure": "124/78",
                    "feeling": "good",
                    "taking_medication": True,
                    "medication_name": "Perindopril 5mg",
                }
            },
            format="json",
        )
        self.assertEqual(corrected.status_code, 201, corrected.data)
        self.assertEqual(corrected.data["revision"], 2)

        original_second = Submission.objects.get(id=second_id)
        self.assertFalse(original_second.is_current)
        self.assertEqual(original_second.answers["blood_pressure"], "126/80")
        self.client.post("/api/v1/patient/logout/", format="json")

        # 38-39. Publishing version 2 leaves every historical submission untouched.
        self.login(owner)
        new_draft = self.client.post(f"/api/v1/forms/{form_id}/versions/", {}, format="json")
        self.assertEqual(new_draft.status_code, 201, new_draft.data)

        changed_schema = copy.deepcopy(new_draft.data["schema"])
        changed_schema["sections"][0]["fields"].append(
            {
                "key": "resting_heart_rate",
                "type": "number",
                "label": "Resting heart rate",
                "unit": "bpm",
            }
        )
        self.client.put(
            f"/api/v1/form-versions/{new_draft.data['id']}/schema/",
            {"schema": changed_schema},
            format="json",
        )
        version_two = self.client.post(f"/api/v1/forms/{form_id}/publish/", format="json")
        self.assertEqual(version_two.data["version"], 2)

        frozen = self.client.get(f"/api/v1/form-versions/{version_one_id}/")
        self.assertEqual(frozen.data["schema"], version_one_schema)
        self.assertNotIn(
            "resting_heart_rate",
            [f["key"] for f in frozen.data["schema"]["sections"][0]["fields"]],
        )

        historical = self.client.get(f"/api/v1/submissions/{submission_id}/")
        self.assertEqual(historical.data["form_version_number"], 1)
        self.assertEqual(historical.data["form_schema"], version_one_schema)

        # 40. The dashboard reflects the finished work.
        dashboard = self.client.get("/api/v1/reports/dashboard/")
        self.assertEqual(dashboard.data["patients"]["total"], 1)
        self.assertEqual(dashboard.data["submissions"]["total"], 3)
        self.assertGreater(dashboard.data["completion_rate"], 0)
