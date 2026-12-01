"""Regression coverage for replay-safe, locked Daraja settlement callbacks."""

from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import Mock, patch

from django.test import TestCase, override_settings

from nht_sacco.apps.payments.daraja import DarajaClient
from nht_sacco.apps.payments.models import PaymentStatus


@override_settings(TESTING=True)
class DarajaSettlementIdempotencyTests(TestCase):
    def setUp(self):
        self.payment = SimpleNamespace(
            pk="payment-uuid",
            idempotency_key="checkout-123",
            status=PaymentStatus.SUCCESS,
            amount=Decimal("125.00"),
            provider_transaction_id="QWE123ABC",
            payment_reference="NHT-PAY-2026-0001",
            phone_number="254712345678",
            invoice=SimpleNamespace(invoice_number="NHT-INV-2026-0001"),
            save=Mock(),
        )
        self.locked_queryset = Mock()
        self.locked_queryset.first.return_value = self.payment
        self.locked_manager = Mock()
        self.locked_manager.filter.return_value = self.locked_queryset

    def callback(self, *, result_code=0, receipt="QWE123ABC", amount="125.00"):
        callback = {
            "ResultCode": result_code,
            "ResultDesc": "Callback result",
            "CheckoutRequestID": "checkout-123",
        }
        if result_code == 0:
            callback["CallbackMetadata"] = {
                "Item": [
                    {"Name": "MpesaReceiptNumber", "Value": receipt},
                    {"Name": "Amount", "Value": amount},
                    {"Name": "PhoneNumber", "Value": 254712345678},
                ]
            }
        return {"Body": {"stkCallback": callback}}

    @patch("nht_sacco.apps.payments.daraja.ConfigurationService.get_secret", return_value="")
    @patch("nht_sacco.apps.payments.daraja.Payment.objects.select_for_update")
    @patch("nht_sacco.apps.payments.daraja.AccountingService.record_payment_settlement")
    def test_identical_success_callback_is_idempotent(self, settle, select_for_update, get_secret):
        select_for_update.return_value = self.locked_manager

        result = DarajaClient.process_stk_callback(self.callback(), token=None)

        self.assertEqual(result["ResultCode"], 0)
        self.assertIn("Idempotent", result["ResultDesc"])
        settle.assert_not_called()
        select_for_update.assert_called_once_with()

    @patch("nht_sacco.apps.payments.daraja.ConfigurationService.get_secret", return_value="")
    @patch("nht_sacco.apps.payments.daraja.AuditLog.objects.create")
    @patch("nht_sacco.apps.payments.daraja.Payment.objects.select_for_update")
    @patch("nht_sacco.apps.payments.daraja.AccountingService.record_payment_settlement")
    def test_different_provider_reference_cannot_replay_settled_payment(
        self, settle, select_for_update, audit_create, get_secret
    ):
        select_for_update.return_value = self.locked_manager

        result = DarajaClient.process_stk_callback(
            self.callback(receipt="DIFFERENT123"), token=None
        )

        self.assertEqual(result["ResultCode"], 1)
        self.assertIn("Conflicting provider reference", result["ResultDesc"])
        settle.assert_not_called()
        audit_create.assert_called_once()

    @patch("nht_sacco.apps.payments.daraja.ConfigurationService.get_secret", return_value="")
    @patch("nht_sacco.apps.payments.daraja.AuditLog.objects.create")
    @patch("nht_sacco.apps.payments.daraja.Payment.objects.filter")
    @patch("nht_sacco.apps.payments.daraja.Payment.objects.select_for_update")
    @patch("nht_sacco.apps.payments.daraja.AccountingService.record_payment_settlement")
    def test_provider_reference_owned_by_another_payment_is_rejected(
        self, settle, select_for_update, payment_filter, audit_create, get_secret
    ):
        self.payment.status = PaymentStatus.INITIATED
        self.payment.provider_transaction_id = None
        select_for_update.return_value = self.locked_manager
        payment_filter.return_value.exclude.return_value.exists.return_value = True

        result = DarajaClient.process_stk_callback(self.callback(), token=None)

        self.assertEqual(result["ResultCode"], 1)
        self.assertIn("already been used", result["ResultDesc"])
        settle.assert_not_called()

    @patch("nht_sacco.apps.payments.daraja.ConfigurationService.get_secret", return_value="")
    @patch("nht_sacco.apps.payments.daraja.Payment.objects.select_for_update")
    @patch("nht_sacco.apps.payments.daraja.AccountingService.record_payment_settlement")
    def test_late_failure_callback_never_downgrades_success(
        self, settle, select_for_update, get_secret
    ):
        select_for_update.return_value = self.locked_manager

        result = DarajaClient.process_stk_callback(
            self.callback(result_code=1032), token=None
        )

        self.assertEqual(result["ResultCode"], 0)
        self.assertEqual(self.payment.status, PaymentStatus.SUCCESS)
        self.payment.save.assert_not_called()
        settle.assert_not_called()

    @patch("nht_sacco.apps.payments.daraja.ConfigurationService.get_secret", return_value="")
    @patch("nht_sacco.apps.payments.daraja.AuditLog.objects.create")
    @patch("nht_sacco.apps.payments.daraja.Payment.objects.select_for_update")
    @patch("nht_sacco.apps.payments.daraja.AccountingService.record_payment_settlement")
    def test_amount_mismatch_never_reaches_settlement(
        self, settle, select_for_update, audit_create, get_secret
    ):
        self.payment.status = PaymentStatus.INITIATED
        self.payment.provider_transaction_id = None
        select_for_update.return_value = self.locked_manager

        result = DarajaClient.process_stk_callback(
            self.callback(receipt="QWE123ABC", amount="124.00"), token=None
        )

        self.assertEqual(result["ResultCode"], 1)
        settle.assert_not_called()
