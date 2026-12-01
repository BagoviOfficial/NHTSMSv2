from decimal import Decimal

from django.db import migrations, models


def backfill_existing_credit_notes(apps, schema_editor):
    Invoice = apps.get_model('billing', 'Invoice')
    CreditNote = apps.get_model('billing', 'CreditNote')
    database = schema_editor.connection.alias

    for invoice in Invoice.objects.using(database).all().iterator():
        historical_credits = (
            CreditNote.objects.using(database)
            .filter(invoice_id=invoice.pk)
            .aggregate(total=models.Sum('amount'))['total']
            or Decimal('0.00')
        )
        if historical_credits:
            invoice.credited_amount = historical_credits
            # Before this migration, issued credit notes were incorrectly added
            # to amount_paid. Separate them while preserving the cash-payment
            # component recorded on the invoice.
            invoice.amount_paid = max(
                Decimal('0.00'),
                invoice.amount_paid - historical_credits,
            )
            if invoice.status != 'CANCELLED':
                settled = invoice.amount_paid + invoice.credited_amount
                if invoice.total_amount > Decimal('0.00') and settled >= invoice.total_amount:
                    invoice.status = 'PAID'
                elif settled > Decimal('0.00'):
                    invoice.status = 'PARTIALLY_PAID'
                else:
                    invoice.status = 'ISSUED'
            invoice.save(
                using=database,
                update_fields=['credited_amount', 'amount_paid', 'status'],
            )


class Migration(migrations.Migration):

    dependencies = [
        ('billing', '0002_invoice_branding_version'),
    ]

    operations = [
        migrations.AddField(
            model_name='invoice',
            name='credited_amount',
            field=models.DecimalField(
                decimal_places=2,
                default=Decimal('0.00'),
                max_digits=12,
                verbose_name='Credit Notes Applied (KES)',
            ),
        ),
        migrations.RunPython(
            backfill_existing_credit_notes,
            migrations.RunPython.noop,
        ),
    ]
