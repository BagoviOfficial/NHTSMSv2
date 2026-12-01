"""Member statements must include credit-note allocations as account credits."""

from datetime import date, datetime, timezone
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import Mock, patch

from django.test import SimpleTestCase

from nht_sacco.apps.billing.services import BillingStatementService


class BillingStatementCreditNoteTests(SimpleTestCase):
    @patch("nht_sacco.apps.billing.services.CreditNote.objects.filter")
    @patch("nht_sacco.apps.billing.services.Payment.objects.filter")
    def test_statement_includes_payment_and_credit_note_entries(self, payment_filter, credit_filter):
        invoice_time = datetime(2026, 11, 1, 9, 0, tzinfo=timezone.utc)
        payment_time = datetime(2026, 11, 2, 10, 0, tzinfo=timezone.utc)
        credit_time = datetime(2026, 11, 3, 11, 0, tzinfo=timezone.utc)
        invoice = SimpleNamespace(
            issue_date=date(2026, 11, 1),
            created_at=invoice_time,
            vehicle=None,
            invoice_number="NHT-INV-2026-0001",
            total_amount=Decimal("100.00"),
        )
        payment = SimpleNamespace(
            confirmed_at=payment_time,
            created_at=payment_time,
            provider_transaction_id="MPESA123",
            payment_reference="NHT-PAY-2026-0001",
            invoice=invoice,
            amount=Decimal("60.00"),
            get_method_display=lambda: "M-Pesa",
        )
        credit_note = SimpleNamespace(
            created_at=credit_time,
            credit_number="NHT-CRN-2026-0001",
            invoice=invoice,
            reason="Service adjustment",
            amount=Decimal("20.00"),
        )
        member = SimpleNamespace(
            full_name="Test Member",
            membership_number="NHT-TEST-001",
            invoices=SimpleNamespace(all=lambda: Mock(order_by=lambda *args: [invoice])),
        )
        payment_filter.return_value.select_related.return_value.order_by.return_value = [payment]
        credit_filter.return_value.select_related.return_value.order_by.return_value = [credit_note]

        statement = BillingStatementService.build_member_statement(member)

        self.assertEqual([entry["type"] for entry in statement["entries"]], [
            "INVOICE", "PAYMENT", "CREDIT_NOTE"
        ])
        self.assertEqual(statement["total_debits"], Decimal("100.00"))
        self.assertEqual(statement["total_credits"], Decimal("80.00"))
        self.assertEqual(statement["current_balance"], Decimal("20.00"))
