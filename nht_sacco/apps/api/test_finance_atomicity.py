"""Regression tests for fail-closed invoice ledger posting."""

from unittest.mock import Mock, patch

from django.test import SimpleTestCase

from nht_sacco.apps.api.views_finance import (
    InvoiceAccountingPostingError,
    post_invoice_accounting_or_fail,
)


class InvoiceAccountingAtomicityTests(SimpleTestCase):
    @patch(
        "nht_sacco.apps.api.views_finance.AccountingService.post_invoice_issuance"
    )
    def test_successful_ledger_posting_returns_journal_entry(self, post_entry):
        invoice = Mock(pk="invoice-123")
        user = Mock()
        journal_entry = Mock()
        post_entry.return_value = journal_entry

        result = post_invoice_accounting_or_fail(invoice, user)

        self.assertIs(result, journal_entry)
        post_entry.assert_called_once_with(invoice, user=user)

    @patch(
        "nht_sacco.apps.api.views_finance.AccountingService.post_invoice_issuance",
        side_effect=RuntimeError("sensitive database diagnostic"),
    )
    def test_ledger_failure_raises_safe_service_unavailable_error(self, post_entry):
        invoice = Mock(pk="invoice-123")
        user = Mock()

        with self.assertRaises(InvoiceAccountingPostingError) as raised:
            post_invoice_accounting_or_fail(invoice, user)

        self.assertEqual(raised.exception.status_code, 503)
        self.assertEqual(
            raised.exception.default_code,
            "invoice_accounting_posting_failed",
        )
        self.assertNotIn(
            "sensitive database diagnostic",
            str(raised.exception.detail),
        )
        post_entry.assert_called_once_with(invoice, user=user)
