"""Regression tests for confirmed-TOTP session enforcement."""

import json
from types import SimpleNamespace
from unittest.mock import Mock, patch

from django.http import HttpResponse
from django.test import SimpleTestCase

from nht_sacco.apps.accounts.middleware import SessionSecurityMiddleware


class MfaSessionEnforcementTests(SimpleTestCase):
    def setUp(self):
        self.user = SimpleNamespace(
            pk="user-123",
            is_authenticated=True,
            is_staff=False,
            is_management_staff=False,
            must_change_password=False,
        )
        self.session = {}
        self.request = SimpleNamespace(
            user=self.user,
            session=self.session,
            path="/api/v1/members/",
            META={},
        )
        self.get_response = Mock(return_value=HttpResponse("ok"))
        self.middleware = SessionSecurityMiddleware(self.get_response)

    def _mock_totp_devices(self, enabled):
        query = Mock()
        query.exists.return_value = enabled
        return patch(
            "django_otp.plugins.otp_totp.models.TOTPDevice.objects.filter",
            return_value=query,
        )

    def test_confirmed_totp_blocks_protected_api_until_verified(self):
        with self._mock_totp_devices(True):
            response = self.middleware(self.request)

        self.assertEqual(response.status_code, 403)
        self.assertTrue(json.loads(response.content)["mfa_required"])
        self.assertEqual(self.session["mfa_pending_user_id"], "user-123")
        self.get_response.assert_not_called()

    def test_verified_marker_is_bound_to_current_user(self):
        self.session["mfa_verified_user_id"] = "user-123"
        with self._mock_totp_devices(True):
            response = self.middleware(self.request)

        self.assertEqual(response.status_code, 200)
        self.get_response.assert_called_once_with(self.request)

    def test_confirmed_totp_allows_me_endpoint_for_challenge_bootstrap(self):
        self.request.path = "/api/v1/auth/me/"
        with self._mock_totp_devices(True):
            response = self.middleware(self.request)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.session["mfa_pending_user_id"], "user-123")

    def test_confirmed_totp_allows_only_the_verification_endpoint_before_challenge(self):
        self.request.path = "/api/v1/auth/mfa/verify/"
        with self._mock_totp_devices(True):
            response = self.middleware(self.request)

        self.assertEqual(response.status_code, 200)

    def test_users_without_confirmed_totp_are_not_forced_into_mfa(self):
        with self._mock_totp_devices(False):
            response = self.middleware(self.request)

        self.assertEqual(response.status_code, 200)
        self.assertNotIn("mfa_pending_user_id", self.session)
