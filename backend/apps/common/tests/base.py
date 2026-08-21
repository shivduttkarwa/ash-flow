"""Shared API test case helpers."""

from __future__ import annotations

from typing import Any

from django.core.cache import cache
from django.test import TestCase
from rest_framework.test import APIClient

from apps.common.tests.factories import DEFAULT_PASSWORD


class APITestCase(TestCase):
    """Base class that signs users in the way the real client does: with cookies."""

    def setUp(self) -> None:
        super().setUp()
        cache.clear()
        self.client = APIClient()

    def tearDown(self) -> None:
        cache.clear()
        super().tearDown()

    # -- staff -------------------------------------------------------------------------
    def login(self, user, password: str = DEFAULT_PASSWORD, organization=None) -> Any:
        response = self.client.post(
            "/api/v1/auth/login/", {"email": user.email, "password": password}, format="json"
        )
        assert response.status_code == 200, response.data
        if organization is not None:
            self.client.credentials(HTTP_X_ORGANIZATION=str(organization.id))
        return response

    def logout(self) -> None:
        self.client.post("/api/v1/auth/logout/", format="json")
        self.client.credentials()

    def as_organization(self, organization) -> None:
        self.client.credentials(HTTP_X_ORGANIZATION=str(organization.id))

    # -- patient portal ----------------------------------------------------------------
    def patient_login(self, raw_token: str) -> Any:
        """Complete the two-step portal sign-in and keep the session cookie.

        Tests sign the same patient in several times within milliseconds, which the
        real "three codes per minute" limit would (correctly) block. Ageing the earlier
        challenges stands in for the time that would have passed in reality; the limit
        itself is exercised directly in the security suite.
        """
        from datetime import timedelta

        from django.utils import timezone

        from apps.patients.models import AccessChallenge

        AccessChallenge.objects.update(created_at=timezone.now() - timedelta(minutes=5))

        start = self.client.post(
            "/api/v1/patient/access/verify/", {"token": raw_token}, format="json"
        )
        assert start.status_code == 200, start.data
        challenge_id = start.data["id"]

        challenge = AccessChallenge.objects.get(id=challenge_id)
        code = self._code_for(challenge)
        confirm = self.client.post(
            "/api/v1/patient/access/confirm/",
            {"challenge_id": challenge_id, "code": code},
            format="json",
        )
        assert confirm.status_code == 200, confirm.data
        return confirm

    @staticmethod
    def _code_for(challenge) -> str:
        """Recover the one-time code from the notification the system just sent."""
        from apps.notifications.constants import NotificationType
        from apps.notifications.models import Notification

        notification = (
            Notification.objects.filter(
                recipient_patient=challenge.access.patient,
                notification_type=NotificationType.ACCESS_OTP,
            )
            .order_by("-created_at")
            .first()
        )
        assert notification is not None, "No OTP notification was created"
        digits = [part for part in notification.body.split() if part.rstrip(".").isdigit()]
        assert digits, f"No code found in notification body: {notification.body!r}"
        return digits[0].rstrip(".")

    def deliver_notifications(self):
        """Run transaction.on_commit callbacks so queued deliveries actually happen.

        `TestCase` wraps each test in a transaction that never commits, so the delivery
        hook registered by `notify()` would otherwise never fire.
        """
        return self.captureOnCommitCallbacks(execute=True)

    # -- assertions --------------------------------------------------------------------
    def assertErrorCode(self, response, code: str) -> None:
        self.assertIn("error", response.data, response.data)
        self.assertEqual(response.data["error"]["code"], code, response.data)
