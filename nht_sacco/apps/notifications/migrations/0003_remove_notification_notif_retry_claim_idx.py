# Align notification retry-claim index state with the Notification model.

from django.db import migrations


class Migration(migrations.Migration):

    dependencies = [
        ("notifications", "0002_notification_retry_claim"),
    ]

    operations = [
        migrations.RemoveIndex(
            model_name="notification",
            name="notif_retry_claim_idx",
        ),
    ]
