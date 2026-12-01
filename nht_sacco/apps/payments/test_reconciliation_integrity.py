from decimal import Decimal
from django.test import SimpleTestCase

from .models import ReconciliationException
from .reconciliation import journal_integrity_findings


class JournalReconciliationIntegrityTests(SimpleTestCase):
    def test_missing_journal_is_reported(self):
        findings = journal_integrity_findings("PAY-1", Decimal("50.00"), [])
        self.assertEqual([item[0] for item in findings], [
            ReconciliationException.ExceptionType.MISSING_JOURNAL
        ])

    def test_unposted_unbalanced_and_wrong_amount_journal_is_reported(self):
        findings = journal_integrity_findings(
            "PAY-2",
            Decimal("50.00"),
            [{
                "entry_number": "JRN-2",
                "is_posted": False,
                "debit_total": Decimal("40.00"),
                "credit_total": Decimal("35.00"),
            }],
        )
        types = {item[0] for item in findings}
        self.assertEqual(types, {
            ReconciliationException.ExceptionType.UNPOSTED_JOURNAL,
            ReconciliationException.ExceptionType.UNBALANCED_JOURNAL,
            ReconciliationException.ExceptionType.JOURNAL_AMOUNT_MISMATCH,
        })

    def test_multiple_journals_are_reported(self):
        row = {
            "entry_number": "JRN-3",
            "is_posted": True,
            "debit_total": Decimal("50.00"),
            "credit_total": Decimal("50.00"),
        }
        findings = journal_integrity_findings("PAY-3", Decimal("50.00"), [row, row])
        self.assertEqual([item[0] for item in findings], [
            ReconciliationException.ExceptionType.DUPLICATE_JOURNAL
        ])

    def test_exactly_one_balanced_posted_journal_matches(self):
        findings = journal_integrity_findings(
            "PAY-4",
            Decimal("50.00"),
            [{
                "entry_number": "JRN-4",
                "is_posted": True,
                "debit_total": Decimal("50.00"),
                "credit_total": Decimal("50.00"),
            }],
        )
        self.assertEqual(findings, [])
