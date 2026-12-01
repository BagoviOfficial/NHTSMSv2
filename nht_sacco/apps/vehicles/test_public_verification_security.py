"""Regression tests for public compliance-card QR verification controls."""

from django.core.cache import cache
from django.http import HttpResponse
from django.test import TestCase, override_settings
from django.urls import reverse
from unittest.mock import patch


@override_settings(TESTING=True)
class ComplianceCardPublicVerificationSecurityTests(TestCase):
    def setUp(self):
        cache.clear()
        self.url = reverse("compliance_card_public_verify", kwargs={"token": "A" * 32})
        self.safe_result = {
            "outcome": "VALID",
            "is_valid": True,
            "headline": "Valid Compliance Certificate",
            "detail": "Verified against the SACCO registry.",
            "card": {"certificate_number": "NHT-CMP-2026-0001"},
        }
        self.render_patcher = patch(
            "nht_sacco.apps.vehicles.views.render_mui_app",
            side_effect=lambda *args, status=200, **kwargs: HttpResponse("verification", status=status),
        )
        self.render_patcher.start()
        self.addCleanup(self.render_patcher.stop)
        self.evaluate_patcher = patch(
            "nht_sacco.apps.vehicles.views.ComplianceCardService.evaluate_live_status",
            return_value=self.safe_result,
        )
        self.evaluate_patcher.start()
        self.addCleanup(self.evaluate_patcher.stop)

    def tearDown(self):
        cache.clear()

    def test_rate_limit_uses_proxy_overwritten_real_ip_not_client_forwarded_for(self):
        response = self.client.get(
            self.url,
            HTTP_X_REAL_IP="198.51.100.24",
            HTTP_X_FORWARDED_FOR="203.0.113.99, 198.51.100.24",
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(cache.get("nht:qr_verify_rl:198.51.100.24"), 1)
        self.assertIsNone(cache.get("nht:qr_verify_rl:203.0.113.99"))

    def test_rate_limit_blocks_request_after_sixty_requests_from_same_ip(self):
        for _ in range(60):
            response = self.client.get(self.url, HTTP_X_REAL_IP="198.51.100.25")
            self.assertEqual(response.status_code, 200)

        response = self.client.get(self.url, HTTP_X_REAL_IP="198.51.100.25")
        self.assertEqual(response.status_code, 429)
        self.assertEqual(cache.get("nht:qr_verify_rl:198.51.100.25"), 60)

    def test_verification_response_is_not_cacheable_or_indexable(self):
        response = self.client.get(self.url, HTTP_X_REAL_IP="198.51.100.26")

        self.assertEqual(response.status_code, 200)
        self.assertIn("no-store", response["Cache-Control"])
        self.assertEqual(response["X-Robots-Tag"], "noindex, nofollow")

    def test_invalid_token_returns_not_found_without_cache_headers(self):
        self.evaluate_patcher.stop()
        self.evaluate_patcher = patch(
            "nht_sacco.apps.vehicles.views.ComplianceCardService.evaluate_live_status",
            return_value={**self.safe_result, "outcome": "INVALID"},
        )
        self.evaluate_patcher.start()

        response = self.client.get(self.url, HTTP_X_REAL_IP="198.51.100.27")

        self.assertEqual(response.status_code, 404)
        self.assertIn("no-store", response["Cache-Control"])
        self.assertEqual(response["X-Robots-Tag"], "noindex, nofollow")
