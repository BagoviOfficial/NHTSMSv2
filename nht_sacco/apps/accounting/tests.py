from datetime import date
from decimal import Decimal

from django.core.exceptions import ValidationError
from django.test import TestCase

from .models import Account, AccountType, FinancialPeriod, JournalEntry, JournalLine


class LedgerIntegrityTests(TestCase):
    def setUp(self):
        self.period = FinancialPeriod.objects.create(
            name="FY2026-Q4",
            start_date=date(2026, 10, 1),
            end_date=date(2026, 12, 31),
        )
        self.debit_account = Account.objects.create(
            code="TEST-DR", name="Test debit", type=AccountType.ASSET
        )
        self.credit_account = Account.objects.create(
            code="TEST-CR", name="Test credit", type=AccountType.REVENUE
        )
        self.entry = JournalEntry.objects.create(
            entry_number="NHT-JRN-TEST-0001",
            date=date(2026, 11, 30),
            period=self.period,
            reference="TEST-REF-0001",
            narration="Ledger integrity test",
            is_posted=False,
        )

    def add_balanced_lines(self):
        JournalLine.objects.create(
            journal_entry=self.entry,
            account=self.debit_account,
            debit=Decimal("100.00"),
            credit=Decimal("0.00"),
        )
        JournalLine.objects.create(
            journal_entry=self.entry,
            account=self.credit_account,
            debit=Decimal("0.00"),
            credit=Decimal("100.00"),
        )

    def test_posting_requires_balanced_lines(self):
        with self.assertRaises(ValidationError):
            self.entry.is_posted = True
            self.entry.save(update_fields=["is_posted"])

    def test_posted_entry_and_lines_are_immutable(self):
        self.add_balanced_lines()
        self.entry.is_posted = True
        self.entry.save(update_fields=["is_posted"])

        self.entry.narration = "Tampered narration"
        with self.assertRaises(ValidationError):
            self.entry.save()

        line = self.entry.lines.first()
        line.debit = Decimal("99.00")
        with self.assertRaises(ValidationError):
            line.save()
        with self.assertRaises(ValidationError):
            line.delete()

    def test_journal_line_requires_exactly_one_positive_side(self):
        with self.assertRaises(ValidationError):
            JournalLine.objects.create(
                journal_entry=self.entry,
                account=self.debit_account,
                debit=Decimal("0.00"),
                credit=Decimal("0.00"),
            )
        with self.assertRaises(ValidationError):
            JournalLine.objects.create(
                journal_entry=self.entry,
                account=self.debit_account,
                debit=Decimal("10.00"),
                credit=Decimal("10.00"),
            )

    def test_financial_periods_cannot_overlap(self):
        with self.assertRaises(ValidationError):
            FinancialPeriod.objects.create(
                name="OVERLAPPING-PERIOD",
                start_date=date(2026, 12, 1),
                end_date=date(2027, 1, 31),
            )

    def test_journal_date_must_belong_to_period(self):
        with self.assertRaises(ValidationError):
            JournalEntry.objects.create(
                entry_number="NHT-JRN-TEST-0002",
                date=date(2027, 1, 1),
                period=self.period,
                reference="OUTSIDE-PERIOD",
                narration="Outside period",
                is_posted=False,
            )
