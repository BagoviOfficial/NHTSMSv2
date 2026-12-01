from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("payments", "0003_receipt_branding_version"),
    ]

    operations = [
        migrations.AlterField(
            model_name="reconciliationexception",
            name="exception_type",
            field=models.CharField(
                choices=[
                    ("UNMATCHED_INITIATED", "Stale Initiated Payment (No Callback)"),
                    ("MISSING_RECEIPT", "Confirmed Payment Missing Receipt"),
                    ("MISSING_JOURNAL", "Confirmed Payment Missing GL Journal"),
                    ("DUPLICATE_PROVIDER_REF", "Duplicate Provider Transaction Reference"),
                    ("UNDERPAYMENT", "Partial / Underpayment Balance Remaining"),
                    ("OVERPAYMENT", "Overpayment Exceeding Invoice Total"),
                    ("AMOUNT_MISMATCH", "Invoice Paid Amount Mismatch"),
                    ("DUPLICATE_JOURNAL", "Multiple GL Journals for One Payment"),
                    ("UNPOSTED_JOURNAL", "Payment Journal Is Not Posted"),
                    ("UNBALANCED_JOURNAL", "Payment Journal Is Not Balanced"),
                    ("JOURNAL_AMOUNT_MISMATCH", "Journal Amount Does Not Match Payment"),
                ],
                db_index=True,
                max_length=35,
            ),
        ),
    ]
