from django.core.management.base import BaseCommand, CommandError

from nht_sacco.apps.audit.integrity import (
    AuditChainIntegrityError,
    verify_audit_chain,
)


class Command(BaseCommand):
    help = 'Verify the audit log hash chain and its recorded chain head.'

    def handle(self, *args, **options):
        try:
            result = verify_audit_chain()
        except AuditChainIntegrityError as exc:
            raise CommandError(str(exc)) from exc

        self.stdout.write(self.style.SUCCESS(
            f"Audit chain verified: {result['events_checked']} event(s); "
            f"head={result['head_hash'] or 'EMPTY'}."
        ))
