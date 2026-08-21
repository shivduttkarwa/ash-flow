"""Operational endpoints: liveness and readiness."""

from __future__ import annotations

from django.conf import settings
from django.core.cache import cache
from django.db import connection
from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.permissions import AllowAny
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView


@extend_schema(tags=["ops"], auth=[], responses={200: dict})
class HealthView(APIView):
    """Liveness: the process is up. Deliberately does not touch dependencies."""

    authentication_classes: list = []
    permission_classes = [AllowAny]

    def get(self, request: Request) -> Response:
        return Response({"status": "ok", "version": settings.SPECTACULAR_SETTINGS["VERSION"]})


@extend_schema(tags=["ops"], auth=[], responses={200: dict, 503: dict})
class ReadinessView(APIView):
    """Readiness: dependencies required to serve traffic are reachable."""

    authentication_classes: list = []
    permission_classes = [AllowAny]

    def get(self, request: Request) -> Response:
        checks = {"database": self._check_database(), "cache": self._check_cache()}
        healthy = all(checks.values())
        return Response(
            {"status": "ready" if healthy else "degraded", "checks": checks},
            status=status.HTTP_200_OK if healthy else status.HTTP_503_SERVICE_UNAVAILABLE,
        )

    @staticmethod
    def _check_database() -> bool:
        try:
            with connection.cursor() as cursor:
                cursor.execute("SELECT 1")
                cursor.fetchone()
        except Exception:  # noqa: BLE001 - readiness must never raise
            return False
        return True

    @staticmethod
    def _check_cache() -> bool:
        try:
            cache.set("readiness-probe", "1", 5)
            return cache.get("readiness-probe") == "1"
        except Exception:  # noqa: BLE001
            return False
