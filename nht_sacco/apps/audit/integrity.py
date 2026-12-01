"""Reusable verification for the append-only audit hash chain."""

import hashlib
import json

from .models import AuditChainState, AuditLog


class AuditChainIntegrityError(Exception):
    """Raised when an audit event or the persisted chain head fails verification."""


def verify_audit_chain():
    """Verify every event and the stored chain head without modifying database rows."""
    previous_hash = ''
    last_id = None
    checked = 0

    for entry in AuditLog.objects.order_by('timestamp', 'id').iterator():
        if entry.previous_hash != previous_hash:
            raise AuditChainIntegrityError(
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
            raise AuditChainIntegrityError(
                f'Audit event hash mismatch at event {entry.pk}.'
            )

        previous_hash = expected_hash
        last_id = entry.pk
        checked += 1

    try:
        state = AuditChainState.objects.get(pk=1)
    except AuditChainState.DoesNotExist as exc:
        raise AuditChainIntegrityError('Audit chain state row is missing.') from exc

    if state.last_hash != previous_hash or state.last_event_id != last_id:
        raise AuditChainIntegrityError(
            'Audit chain head does not match the verified event sequence.'
        )

    return {
        'ok': True,
        'events_checked': checked,
        'head_hash': previous_hash,
        'last_event_id': str(last_id) if last_id else None,
    }
