"""Regression tests for Daraja callback authentication and correlation."""

from unittest.mock import patch

from django.test import TestCase, override_settings

from nht_sacco.apps.payments.daraja import DarajaClient


class DarajaCallbackSecurityTests(TestCase):
    @override_settings(TESTING=False, MPESA_CALLBACK_TOKEN="")
    @patch("nht_sacco.apps.payments.daraja.ConfigurationService.get_secret", return_value="")
    def test_production_callback_fails_closed_without_configured_secret(self, get_secret):
        result = DarajaClient.process_stk_callback({}, token="attacker-supplied-value")

        self.assertEqual(result["ResultCode"], 1)
        self.assertEqual(result["ResultDesc"], "Authentication failed")
        get_secret.assert_called_once()

    @override_settings(TESTING=False, MPESA_CALLBACK_TOKEN="configured-test-secret")
    @patch(
        "nht_sacco.apps.payments.daraja.ConfigurationService.get_secret",
        return_value="configured-test-secret",
    )
    @patch("nht_sacco.apps.payments.daraja.Payment.objects.select_for_update")
    def test_callback_uses_only_checkout_request_id_for_correlation(self, payment_select_for_update, get_secret):
        payment_select_for_update.return_value.filter.return_value.first.return_value = None
        payload = {
            "Body": {
                "stkCallback": {
                    "ResultCode": 0,
                    "CheckoutRequestID": "checkout-id-123",
                    "AccountReference": "INVOICE-REFERENCE-MUST-NOT-BE-USED",
                }
            }
        }

        result = DarajaClient.process_stk_callback(payload, token="configured-test-secret")

        self.assertEqual(result["ResultCode"], 1)
        payment_select_for_update.return_value.filter.assert_called_once_with(idempotency_key="checkout-id-123")

    @override_settings(TESTING=False, MPESA_CALLBACK_TOKEN="configured-test-secret")
    @patch(
        "nht_sacco.apps.payments.daraja.ConfigurationService.get_secret",
        return_value="configured-test-secret",
    )
    def test_invalid_callback_token_is_not_reflected_in_response(self, get_secret):
        result = DarajaClient.process_stk_callback({}, token="sensitive-incoming-token")

        self.assertNotIn("sensitive-incoming-token", result["ResultDesc"])
