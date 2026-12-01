import hashlib
import json

from django.core.management.base import BaseCommand, CommandError

from nht_sacco.apps.audit.models import AuditChainState, AuditLog


class Command(BaseCommand):
    help = 'Verify the audit log hash chain and its recorded chain head.'

    def handle(self, *args, **options):
        previous_hash = ''
        last_id = None
        checked = 0

        for entry in AuditLog.objects.order_by('timestamp', 'id').iterator():
            if entry.previous_hash != previous_hash:
                raise CommandError(
                    f'Audit chain predecessor mismatch at event {entry.pk}.'
                )

            canonical = json.dumps(
                AuditLog._hash_payload(entry),
                sort_keys=True,
                separators=(',', ':'),
                ensure_ascii=False,
            )
            expected_hash = hashlib.sha256(canonical.encode('utf-8')).hexdigest()
            if entry.event_hash != expected_hash:
                raise CommandError(f'Audit event hash mismatch at event {entry.pk}.')

            previous_hash = expected_hash
            last_id = entry.pk
            checked += 1

        try:
            state = AuditChainState.objects.get(pk=1)
        except AuditChainState.DoesNotExist as exc:
            raise CommandError('Audit chain state row is missing.') from exc

        if state.last_hash != previous_hash or state.last_event_id != last_id:
            raise CommandError('Audit chain head does not match the verified event sequence.')

        self.stdout.write(self.style.SUCCESS(
            f'Audit chain verified: {checked} event(s); head={previous_hash or "EMPTY"}.'
        ))
