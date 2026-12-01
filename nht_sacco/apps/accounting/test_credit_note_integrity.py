"""Regression tests for invoice credit-note and allocation integrity."""

from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import Mock, call, patch

from django.core.exceptions import ValidationError
from django.test import SimpleTestCase

from nht_sacco.apps.accounting.services import AccountingService
from nht_sacco.apps.billing.models import Invoice


class CreditNoteLedgerIntegrityTests(SimpleTestCase):
    def setUp(self):
        self.invoice = SimpleNamespace(
            pk="invoice-1",
            invoice_number="NHT-INV-2026-0001",
            total_amount=Decimal("120.00"),
            subtotal=Decimal("100.00"),
            statutory_total=Decimal("20.00"),
            amount_paid=Decimal("0.00"),
            credited_amount=Decimal("0.00"),
            status="ISSUED",
            save=Mock(),
        )
        self.user = SimpleNamespace(username="finance-checker", is_authenticated=True)
        self.locked_queryset = Mock()
        self.locked_queryset.get.return_value = self.invoice
        self.invoice_manager = Mock()
        self.invoice_manager.select_for_update.return_value = self.locked_queryset

    @patch("nht_sacco.apps.accounting.services.AuditLog.objects.create")
    @patch("nht_sacco.apps.accounting.services.JournalLine.objects.create")
    @patch("nht_sacco.apps.accounting.services.JournalEntry.generate_entry_number", return_value="NHT-JRN-TEST-1")
    @patch("nht_sacco.apps.accounting.services.JournalEntry.objects.create")
    @patch("nht_sacco.apps.accounting.services.AccountingService.get_or_create_current_period")
    @patch("nht_sacco.apps.accounting.services.Account.objects.get")
    @patch("nht_sacco.apps.accounting.services.CreditNote.generate_credit_number", return_value="NHT-CRN-TEST-1")
    @patch("nht_sacco.apps.accounting.services.CreditNote.objects.create")
    @patch("nht_sacco.apps.accounting.services.Invoice.objects.select_for_update")
    def test_credit_note_posts_balanced_revenue_statutory_and_receivable_lines(
        self,
        select_for_update,
        create_credit_note,
        generate_credit_number,
        account_get,
        get_period,
        create_journal,
        generate_journal_number,
        create_line,
        audit_create,
    ):
        select_for_update.return_value = self.invoice_manager
        accounts = {code: SimpleNamespace(code=code) for code in ("1100", "4020", "2020")}
        account_get.side_effect = lambda code: accounts[code]
        credit_note = Mock(credit_number="NHT-CRN-TEST-1")
        create_credit_note.return_value = credit_note
        journal = Mock(entry_number="NHT-JRN-TEST-1")
        create_journal.return_value = journal
        get_period.return_value = Mock()

        result = AccountingService.issue_credit_note(
            invoice=self.invoice,
            amount=Decimal("60.00"),
            reason="Service adjustment",
            user=self.user,
        )

        self.assertIs(result["credit_note"], credit_note)
        self.assertEqual(self.invoice.credited_amount, Decimal("60.00"))
        self.assertEqual(self.invoice.status, "PARTIALLY_PAID")
        self.assertEqual(create_line.call_count, 3)
        line_calls = create_line.call_args_list
        self.assertEqual(line_calls[0].kwargs["debit"], Decimal("50.00"))
        self.assertEqual(line_calls[1].kwargs["debit"], Decimal("10.00"))
        self.assertEqual(line_calls[2].kwargs["credit"], Decimal("60.00"))
        journal.verify_balance.assert_called_once()
        journal.save.assert_called_once_with(update_fields=["is_posted"])
        audit_create.assert_called_once()

    @patch("nht_sacco.apps.accounting.services.CreditNote.objects.create")
    @patch("nht_sacco.apps.accounting.services.Invoice.objects.select_for_update")
    def test_credit_note_cannot_exceed_outstanding_balance(self, select_for_update, create_credit_note):
        self.invoice.amount_paid = Decimal("90.00")
        select_for_update.return_value = self.invoice_manager

        with self.assertRaises(ValidationError):
            AccountingService.issue_credit_note(
                invoice=self.invoice,
                amount=Decimal("40.00"),
                reason="Excess adjustment",
                user=self.user,
            )

        create_credit_note.assert_not_called()

    @patch("nht_sacco.apps.accounting.services.CreditNote.objects.create")
    @patch("nht_sacco.apps.accounting.services.Invoice.objects.select_for_update")
    def test_non_finite_credit_amount_is_rejected(self, select_for_update, create_credit_note):
        select_for_update.return_value = self.invoice_manager

        with self.assertRaises(ValidationError):
            AccountingService.issue_credit_note(
                invoice=self.invoice,
                amount=Decimal("NaN"),
                reason="Invalid amount",
                user=self.user,
            )

        create_credit_note.assert_not_called()


class InvoicePaymentAllocationTests(SimpleTestCase):
    def setUp(self):
        self.invoice = Invoice()
        self.invoice.pk = "invoice-2"
        self.invoice.total_amount = Decimal("100.00")
        self.invoice.amount_paid = Decimal("50.00")
        self.invoice.credited_amount = Decimal("20.00")
        self.invoice.status = "PARTIALLY_PAID"

    @patch("nht_sacco.apps.billing.models.Invoice.objects.select_for_update")
    def test_payment_cannot_exceed_balance_after_credit_notes(self, select_for_update):
        locked = Mock()
        locked.total_amount = Decimal("100.00")
        locked.amount_paid = Decimal("50.00")
        locked.credited_amount = Decimal("20.00")
        select_for_update.return_value.get.return_value = locked

        with self.assertRaises(ValidationError):
            self.invoice.allocate_payment(Decimal("31.00"))

        locked.save.assert_not_called()

    @patch("nht_sacco.apps.billing.models.Invoice.objects.select_for_update")
    def test_payment_allocation_uses_locked_balance(self, select_for_update):
        locked = Mock()
        locked.total_amount = Decimal("100.00")
        locked.amount_paid = Decimal("50.00")
        locked.credited_amount = Decimal("20.00")
        locked.status = "PARTIALLY_PAID"
        locked.updated_at = None
        select_for_update.return_value.get.return_value = locked

        self.invoice.allocate_payment(Decimal("30.00"))

        self.assertEqual(locked.amount_paid, Decimal("80.00"))
        self.assertEqual(locked.status, "PAID")
        locked.save.assert_called_once_with(
            update_fields=["amount_paid", "status", "updated_at"]
        )
