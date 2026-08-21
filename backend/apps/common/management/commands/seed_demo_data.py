"""DEVELOPMENT ONLY seed data.

Creates one demo clinic with staff, patients, published forms, assignments in every
interesting state, a submitted-and-reviewed history and a weekly schedule, so the whole
product can be explored immediately after `migrate`.

This command refuses to run when DEBUG is False unless --force is passed, and it never
touches data it did not create (it is keyed on well-known demo email addresses and
patient numbers).
"""

from __future__ import annotations

from datetime import date, time, timedelta
from typing import Any

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from apps.assignments.constants import AssignmentStatus
from apps.assignments.models import FormAssignment
from apps.assignments.services import create_assignment
from apps.forms.services import create_template, publish_version
from apps.organizations.constants import MembershipRole, MembershipStatus
from apps.organizations.models import Membership, Organization
from apps.organizations.services import create_organization
from apps.patients.services import create_access, create_patient
from apps.schedules.constants import PatientSelection, ScheduleFrequency, VersionPolicy
from apps.schedules.models import FormSchedule
from apps.submissions.services import review, submit

DEMO_PASSWORD = "AshFlowDemo123!"  # noqa: S105 - development fixture only
DEMO_ORG_SLUG = "demo-health-clinic"

STAFF = [
    ("owner@example.com", "Olivia", "Barnes", MembershipRole.OWNER, "Practice owner"),
    ("admin@example.com", "Adam", "Nakamura", MembershipRole.ADMIN, "Practice manager"),
    ("staff@example.com", "Sara", "Whitfield", MembershipRole.STAFF, "Care coordinator"),
    ("doctor@example.com", "Daniel", "Okafor", MembershipRole.REVIEWER, "Consultant physician"),
]

PATIENTS = [
    {
        "patient_number": "P-00001",
        "first_name": "John",
        "last_name": "Doe",
        "date_of_birth": date(1968, 4, 12),
        "gender": "MALE",
        "phone": "+61 400 111 001",
        "email": "john.doe@example.com",
        "address": "12 Rosewood Street, Carlton VIC 3053",
        "emergency_contact_name": "Mary Doe",
        "emergency_contact_phone": "+61 400 111 002",
    },
    {
        "patient_number": "P-00002",
        "first_name": "Priya",
        "last_name": "Raman",
        "date_of_birth": date(1982, 9, 3),
        "gender": "FEMALE",
        "phone": "+61 400 111 003",
        "email": "priya.raman@example.com",
        "address": "3/88 Napier Street, Fitzroy VIC 3065",
        "emergency_contact_name": "Arun Raman",
        "emergency_contact_phone": "+61 400 111 004",
    },
    {
        "patient_number": "P-00003",
        "first_name": "Marcus",
        "last_name": "Ellison",
        "date_of_birth": date(1955, 1, 25),
        "gender": "MALE",
        "phone": "+61 400 111 005",
        "email": "marcus.ellison@example.com",
        "address": "204 Bridge Road, Richmond VIC 3121",
        "emergency_contact_name": "Helen Ellison",
        "emergency_contact_phone": "+61 400 111 006",
    },
    {
        "patient_number": "P-00004",
        "first_name": "Aisha",
        "last_name": "Bello",
        "date_of_birth": date(1991, 6, 17),
        "gender": "FEMALE",
        "phone": "+61 400 111 007",
        "email": "aisha.bello@example.com",
        "address": "17 Glenferrie Road, Hawthorn VIC 3122",
        "emergency_contact_name": "Ibrahim Bello",
        "emergency_contact_phone": "+61 400 111 008",
    },
    {
        "patient_number": "P-00005",
        "first_name": "Tomas",
        "last_name": "Ferreira",
        "date_of_birth": date(1976, 11, 30),
        "gender": "MALE",
        "phone": "+61 400 111 009",
        "email": "tomas.ferreira@example.com",
        "address": "9 Wattle Grove, Preston VIC 3072",
        "emergency_contact_name": "Ana Ferreira",
        "emergency_contact_phone": "+61 400 111 010",
    },
]


def weekly_health_check_schema() -> dict[str, Any]:
    return {
        "sections": [
            {
                "key": "vitals",
                "title": "This week's measurements",
                "description": "Take these readings at roughly the same time each week.",
                "fields": [
                    {
                        "key": "weight",
                        "type": "decimal",
                        "label": "Weight",
                        "unit": "kg",
                        "required": True,
                        "placeholder": "72.5",
                        "validation": {"min": 20, "max": 350, "decimal_places": 1},
                    },
                    {
                        "key": "blood_pressure",
                        "type": "text",
                        "label": "Blood pressure",
                        "help_text": "Systolic over diastolic, for example 130/85.",
                        "placeholder": "130/85",
                        "required": True,
                        "validation": {"pattern": r"^\d{2,3}/\d{2,3}$", "max_length": 7},
                    },
                    {
                        "key": "resting_heart_rate",
                        "type": "number",
                        "label": "Resting heart rate",
                        "unit": "bpm",
                        "validation": {"min": 30, "max": 220},
                    },
                ],
            },
            {
                "key": "wellbeing",
                "title": "How you have been feeling",
                "description": "",
                "fields": [
                    {
                        "key": "feeling",
                        "type": "radio",
                        "label": "Overall, how have you felt this week?",
                        "required": True,
                        "options": [
                            {"value": "good", "label": "Good"},
                            {"value": "ok", "label": "About the same"},
                            {"value": "poor", "label": "Not great"},
                        ],
                    },
                    {
                        "key": "symptoms",
                        "type": "multiselect",
                        "label": "Have you had any of these?",
                        "options": [
                            {"value": "fatigue", "label": "Unusual tiredness"},
                            {"value": "dizziness", "label": "Dizziness"},
                            {"value": "swelling", "label": "Swelling in the legs or feet"},
                            {"value": "breathless", "label": "Shortness of breath"},
                        ],
                    },
                    {
                        "key": "symptom_detail",
                        "type": "textarea",
                        "label": "Tell us a little more about those symptoms",
                        "rows": 4,
                        "visibility": {
                            "match": "all",
                            "conditions": [{"field": "symptoms", "operator": "is_not_empty"}],
                        },
                    },
                ],
            },
            {
                "key": "medication",
                "title": "Medication",
                "description": "",
                "fields": [
                    {
                        "key": "taking_medication",
                        "type": "yes_no",
                        "label": "Are you currently taking any medication?",
                        "required": True,
                    },
                    {
                        "key": "medication_name",
                        "type": "text",
                        "label": "Which medication are you taking?",
                        "required": True,
                        "validation": {"max_length": 200},
                        "visibility": {
                            "match": "all",
                            "conditions": [
                                {
                                    "field": "taking_medication",
                                    "operator": "equals",
                                    "value": True,
                                }
                            ],
                        },
                    },
                    {
                        "key": "missed_doses",
                        "type": "number",
                        "label": "How many doses did you miss this week?",
                        "validation": {"min": 0, "max": 50},
                        "visibility": {
                            "match": "all",
                            "conditions": [
                                {
                                    "field": "taking_medication",
                                    "operator": "equals",
                                    "value": True,
                                }
                            ],
                        },
                    },
                ],
            },
        ]
    }


def medication_review_schema() -> dict[str, Any]:
    return {
        "sections": [
            {
                "key": "review",
                "title": "Medication review",
                "description": "",
                "fields": [
                    {
                        "key": "intro",
                        "type": "description",
                        "label": "Before you start",
                        "content": (
                            "Please have your medication packaging with you so you can "
                            "check the names and doses."
                        ),
                    },
                    {
                        "key": "medication_list",
                        "type": "textarea",
                        "label": "List every medication you are currently taking",
                        "required": True,
                        "rows": 6,
                    },
                    {
                        "key": "side_effects",
                        "type": "yes_no",
                        "label": "Have you noticed any side effects?",
                        "required": True,
                    },
                    {
                        "key": "side_effect_detail",
                        "type": "textarea",
                        "label": "Describe the side effects",
                        "required": True,
                        "rows": 4,
                        "visibility": {
                            "match": "all",
                            "conditions": [
                                {"field": "side_effects", "operator": "equals", "value": True}
                            ],
                        },
                    },
                    {
                        "key": "adherence",
                        "type": "rating",
                        "label": "How easy has it been to take your medication as prescribed?",
                        "help_text": "1 is very difficult, 5 is very easy.",
                        "required": True,
                        "validation": {"max_rating": 5},
                    },
                ],
            }
        ]
    }


def progress_assessment_schema() -> dict[str, Any]:
    return {
        "sections": [
            {
                "key": "mobility",
                "title": "Mobility and daily activity",
                "description": "",
                "fields": [
                    {
                        "key": "walking_minutes",
                        "type": "number",
                        "label": "On an average day, how many minutes do you walk?",
                        "unit": "minutes",
                        "required": True,
                        "validation": {"min": 0, "max": 600},
                    },
                    {
                        "key": "assistance",
                        "type": "select",
                        "label": "Do you need help with everyday tasks?",
                        "required": True,
                        "options": [
                            {"value": "none", "label": "No help needed"},
                            {"value": "some", "label": "Some help"},
                            {"value": "significant", "label": "Significant help"},
                        ],
                    },
                ],
            },
            {
                "key": "goals",
                "title": "Your goals",
                "description": "",
                "fields": [
                    {
                        "key": "goal_progress",
                        "type": "rating",
                        "label": "How much progress have you made toward your goals?",
                        "required": True,
                        "validation": {"max_rating": 5},
                    },
                    {
                        "key": "next_review_date",
                        "type": "date",
                        "label": "When would you like your next review?",
                    },
                    {
                        "key": "notes_for_clinic",
                        "type": "textarea",
                        "label": "Anything you would like the clinic to know?",
                        "rows": 4,
                    },
                ],
            },
        ]
    }


class Command(BaseCommand):
    help = "Populate the database with development demo data (never for production use)."

    def add_arguments(self, parser) -> None:
        parser.add_argument(
            "--force",
            action="store_true",
            help="Run even when DEBUG is False. Intended for CI environments only.",
        )

    @transaction.atomic
    def handle(self, *args, **options) -> None:
        if not settings.DEBUG and not options["force"]:
            raise CommandError(
                "Refusing to seed demo data with DEBUG=False. Pass --force if you are "
                "certain this is not a production database."
            )

        self.stdout.write(self.style.WARNING("Seeding DEVELOPMENT demo data..."))

        organization = self._organization()
        users = self._staff(organization)
        patients = self._patients(organization, users["staff"])
        forms = self._forms(organization, users["admin"])
        self._assignments(organization, patients, forms, users)
        self._schedule(organization, forms["weekly"], patients, users["admin"])

        self.stdout.write(self.style.SUCCESS("\nDemo data ready."))
        self.stdout.write(f"  Organization : {organization.name} ({organization.slug})")
        self.stdout.write(f"  Password     : {DEMO_PASSWORD}")
        for email, *_ in STAFF:
            self.stdout.write(f"  Sign in as   : {email}")
        self.stdout.write(
            "\n  Patient links are printed below. Set EXPOSE_OTP_IN_RESPONSE=1 in .env "
            "to read the one-time code from the API response during development."
        )
        for patient, url in self._access_links:
            self.stdout.write(f"  {patient.full_name}: {url}")

    # -- steps ---------------------------------------------------------------------------

    def _organization(self) -> Organization:
        from django.contrib.auth import get_user_model

        User = get_user_model()
        existing = Organization.objects.filter(slug=DEMO_ORG_SLUG).first()
        if existing is not None:
            self.stdout.write("  Organization already present, reusing it.")
            return existing

        owner_email, first, last, _, title = STAFF[0]
        owner = User.objects.filter(email=owner_email).first()
        if owner is None:
            owner = User.objects.create_user(
                email=owner_email, password=DEMO_PASSWORD, first_name=first, last_name=last
            )
        organization = create_organization(
            name="Demo Health Clinic",
            owner=owner,
            timezone_name="Australia/Melbourne",
            email="reception@demo-health.example",
            phone="+61 3 9000 0000",
            address="440 Collins Street, Melbourne VIC 3000",
        )
        Organization.objects.filter(pk=organization.pk).update(slug=DEMO_ORG_SLUG)
        organization.refresh_from_db()
        Membership.objects.filter(organization=organization, user=owner).update(title=title)
        return organization

    def _staff(self, organization: Organization) -> dict:
        from django.contrib.auth import get_user_model

        User = get_user_model()
        created: dict[str, Any] = {}
        for email, first, last, role, title in STAFF:
            user = User.objects.filter(email=email).first()
            if user is None:
                user = User.objects.create_user(
                    email=email, password=DEMO_PASSWORD, first_name=first, last_name=last
                )
            else:
                user.set_password(DEMO_PASSWORD)
                user.save(update_fields=["password"])
            Membership.objects.get_or_create(
                organization=organization,
                user=user,
                defaults={"role": role, "status": MembershipStatus.ACTIVE, "title": title},
            )
            created[role.lower()] = user
        created["admin"] = created.get("admin") or created["owner"]
        created["staff"] = created.get("staff") or created["owner"]
        return created

    def _patients(self, organization: Organization, created_by) -> list:
        from apps.patients.models import Patient

        self._access_links: list[tuple[Any, str]] = []
        patients = []
        for payload in PATIENTS:
            existing = Patient.objects.filter(
                organization=organization, patient_number=payload["patient_number"]
            ).first()
            if existing is not None:
                patients.append(existing)
                continue
            patient = create_patient(
                organization=organization, data=dict(payload), created_by=created_by
            )
            patients.append(patient)
            _, raw_token = create_access(
                patient=patient, created_by=created_by, send_invitation=False
            )
            self._access_links.append(
                (patient, f"{settings.FRONTEND_BASE_URL}/portal/access/{raw_token}")
            )
        return patients

    def _forms(self, organization: Organization, created_by) -> dict:
        from apps.forms.models import FormTemplate

        definitions = {
            "weekly": ("Weekly Health Check", weekly_health_check_schema()),
            "medication": ("Medication Review", medication_review_schema()),
            "progress": ("Patient Progress Assessment", progress_assessment_schema()),
        }
        forms: dict[str, Any] = {}
        for key, (name, schema) in definitions.items():
            template = FormTemplate.objects.filter(organization=organization, name=name).first()
            if template is None:
                template = create_template(
                    organization=organization,
                    name=name,
                    description=_description_for(key),
                    category="Monitoring",
                    created_by=created_by,
                    schema=schema,
                )
                publish_version(version=template.draft_version, published_by=created_by)
            forms[key] = template
        return forms

    def _assignments(self, organization, patients, forms, users) -> None:
        if FormAssignment.objects.filter(organization=organization).exists():
            self.stdout.write("  Assignments already present, skipping.")
            return

        now = timezone.now()
        weekly = forms["weekly"].current_version
        medication = forms["medication"].current_version
        progress = forms["progress"].current_version

        # Pending, due in three days.
        create_assignment(
            organization=organization,
            patient=patients[0],
            form_version=weekly,
            due_at=now + timedelta(days=3),
            assigned_by=users["staff"],
            send_notification=False,
        )

        # In progress: a draft has been started.
        in_progress = create_assignment(
            organization=organization,
            patient=patients[1],
            form_version=weekly,
            due_at=now + timedelta(days=2),
            assigned_by=users["staff"],
            send_notification=False,
        )
        from apps.submissions.services import save_draft

        save_draft(
            assignment=in_progress,
            answers={"weight": 68.4, "blood_pressure": "118/74"},
            current_section=0,
        )

        # Overdue.
        overdue = create_assignment(
            organization=organization,
            patient=patients[2],
            form_version=weekly,
            due_at=now - timedelta(days=4),
            assigned_by=users["staff"],
            send_notification=False,
        )
        FormAssignment.objects.filter(pk=overdue.pk).update(status=AssignmentStatus.OVERDUE)

        # Submitted, awaiting review.
        submitted = create_assignment(
            organization=organization,
            patient=patients[3],
            form_version=medication,
            due_at=now + timedelta(days=1),
            assigned_by=users["staff"],
            send_notification=False,
        )
        submit(
            assignment=submitted,
            answers={
                "medication_list": "Metformin 500mg twice daily\nAtorvastatin 20mg nightly",
                "side_effects": True,
                "side_effect_detail": "Mild stomach upset in the mornings.",
                "adherence": 4,
            },
        )

        # Submitted and reviewed, plus two weeks of history for comparison.
        for weeks_ago, weight, feeling in ((3, 82.4, "ok"), (2, 81.6, "good"), (1, 81.1, "good")):
            historical = create_assignment(
                organization=organization,
                patient=patients[4],
                form_version=weekly,
                due_at=now - timedelta(weeks=weeks_ago),
                assigned_by=users["staff"],
                allow_duplicate=True,
                send_notification=False,
            )
            submission = submit(
                assignment=historical,
                answers={
                    "weight": weight,
                    "blood_pressure": "128/82",
                    "resting_heart_rate": 72,
                    "feeling": feeling,
                    "symptoms": ["fatigue"],
                    "symptom_detail": "Tired in the afternoons.",
                    "taking_medication": True,
                    "medication_name": "Perindopril 5mg",
                    "missed_doses": 0,
                },
            )
            review(
                submission=submission,
                user=users["reviewer"],
                notes="Readings stable. Continue current plan.",
            )

        create_assignment(
            organization=organization,
            patient=patients[0],
            form_version=progress,
            due_at=now + timedelta(days=10),
            assigned_by=users["staff"],
            send_notification=False,
        )

    def _schedule(self, organization, weekly_form, patients, created_by) -> None:
        if FormSchedule.objects.filter(organization=organization).exists():
            return
        schedule = FormSchedule.objects.create(
            organization=organization,
            name="Weekly health check (Mondays)",
            form_template=weekly_form,
            version_policy=VersionPolicy.LATEST_PUBLISHED,
            frequency=ScheduleFrequency.WEEKLY,
            weekday=0,
            start_date=timezone.now().date() - timedelta(days=28),
            due_time=time(18, 0),
            lead_time_days=2,
            expires_after_days=14,
            send_reminders=True,
            reminder_hours_before=24,
            patient_selection=PatientSelection.SPECIFIC,
            instructions="Please complete this before your Monday evening check-in.",
            created_by=created_by,
        )
        schedule.patients.set(patients[:3])


def _description_for(key: str) -> str:
    return {
        "weekly": "A short weekly check-in covering measurements, wellbeing and medication.",
        "medication": "A periodic review of everything the patient is currently taking.",
        "progress": "A longer assessment of mobility, independence and progress toward goals.",
    }[key]
