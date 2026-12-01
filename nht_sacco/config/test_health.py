"""Regression tests for public health endpoints."""

from unittest.mock import patch

from django.db import OperationalError
from django.test import RequestFactory, SimpleTestCase

from nht_sacco.config.urls import health_live, health_ready


class HealthEndpointTests(SimpleTestCase):
    def setUp(self):
        self.factory = RequestFactory()

    def test_liveness_returns_minimal_success_payload(self):
        response = health_live(self.factory.get("/health/live/"))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["status"], "alive")

    @patch("nht_sacco.config.urls.connection.cursor")
    def test_readiness_hides_database_exception_details(self, cursor):
        cursor.side_effect = OperationalError("private database host and credentials")

        response = health_ready(self.factory.get("/health/ready/"))

        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.json()["database"], "unavailable")
        self.assertNotIn("private database host", response.content.decode())
