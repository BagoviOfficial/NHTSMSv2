from django.core.management.base import BaseCommand

from nht_sacco.apps.audit.security_alerts import evaluate_security_alerts


class Command(BaseCommand):
    help = 'Evaluate recent immutable audit events and create security alerts.'

    def handle(self, *args, **options):
        result = evaluate_security_alerts()
        self.stdout.write(self.style.SUCCESS(
            f"Examined {result['events_examined']} events; "
            f"created or refreshed {result['alerts_created_or_updated']} alerts."
        ))
