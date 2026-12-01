from io import StringIO

from django.core.exceptions import ValidationError
from django.core.management import call_command
from django.db import DatabaseError, connection, transaction
from django.test import TransactionTestCase

from nht_sacco.apps.audit.models import AuditAction, AuditChainState, AuditLog
from nht_sacco.apps.audit.integrity import AuditChainIntegrityError, verify_audit_chain


class AuditChainIntegrityTests(TransactionTestCase):
    def test_events_are_linked_and_chain_state_tracks_head(self):
        first = AuditLog.log_action(action=AuditAction.CREATE, entity_type='VEHICLE', entity_id='v-1')
        second = AuditLog.log_action(action=AuditAction.UPDATE, entity_type='VEHICLE', entity_id='v-1')

        self.assertEqual(first.previous_hash, '')
        self.assertEqual(len(first.event_hash), 64)
        self.assertEqual(second.previous_hash, first.event_hash)
        state = AuditChainState.objects.get(pk=1)
        self.assertEqual(state.last_hash, second.event_hash)
        self.assertEqual(state.last_event_id, second.pk)

    def test_management_command_verifies_a_valid_chain(self):
        AuditLog.log_action(action=AuditAction.CREATE, entity_type='PAYMENT', entity_id='p-1')
        output = StringIO()
        call_command('verify_audit_chain', stdout=output)
        self.assertIn('Audit chain verified: 1 event(s)', output.getvalue())

    def test_model_update_and_delete_are_rejected(self):
        entry = AuditLog.log_action(action=AuditAction.CREATE, entity_type='MEMBER', entity_id='m-1')
        entry.entity_id = 'tampered'
        with self.assertRaises(ValidationError):
            entry.save()
        with self.assertRaises(ValidationError):
            entry.delete()

    def test_queryset_mutation_and_bulk_creation_are_rejected(self):
        entry = AuditLog.log_action(action=AuditAction.CREATE, entity_type='MEMBER', entity_id='m-2')
        with self.assertRaises(ValidationError):
            AuditLog.objects.filter(pk=entry.pk).update(entity_id='tampered')
        with self.assertRaises(ValidationError):
            AuditLog.objects.filter(pk=entry.pk).delete()
        with self.assertRaises(ValidationError):
            AuditLog.objects.bulk_create([])

    def test_verifier_detects_payload_tampering_bypassing_model_guards(self):
        entry = AuditLog.log_action(
            action=AuditAction.CREATE,
            entity_type='PAYMENT',
            entity_id='original-payment',
        )

        # The database trigger must reject ordinary out-of-band UPDATEs.
        with self.assertRaises(DatabaseError):
            with transaction.atomic():
                with connection.cursor() as cursor:
                    cursor.execute(
                        'UPDATE audit_log SET entity_id = %s WHERE id = %s',
                        ['tampered-payment', str(entry.pk)],
                    )

        entry.refresh_from_db()
        self.assertEqual(entry.entity_id, 'original-payment')
        self.assertTrue(verify_audit_chain()['ok'])

        # TransactionTestCase allows the rejected UPDATE transaction to end
        # before PostgreSQL's transactional trigger DDL is issued. Simulate a
        # privileged bypass, then roll back the altered row and DDL together.
        with transaction.atomic():
            with connection.cursor() as cursor:
                cursor.execute('ALTER TABLE audit_log DISABLE TRIGGER USER')
                cursor.execute(
                    'UPDATE audit_log SET entity_id = %s WHERE id = %s',
                    ['tampered-payment', str(entry.pk)],
                )
                cursor.execute('ALTER TABLE audit_log ENABLE TRIGGER USER')

            with self.assertRaisesRegex(AuditChainIntegrityError, 'Audit event hash mismatch'):
                verify_audit_chain()

            transaction.set_rollback(True)

    def test_verifier_detects_a_modified_predecessor_link(self):
        AuditLog.log_action(
            action=AuditAction.CREATE,
            entity_type='MEMBER',
            entity_id='member-1',
        )
        second = AuditLog.log_action(
            action=AuditAction.UPDATE,
            entity_type='MEMBER',
            entity_id='member-1',
        )

        # First prove the append-only trigger rejects the attempted mutation.
        with self.assertRaises(DatabaseError):
            with transaction.atomic():
                with connection.cursor() as cursor:
                    cursor.execute(
                        'UPDATE audit_log SET previous_hash = %s WHERE id = %s',
                        ['', str(second.pk)],
                    )

        second.refresh_from_db()
        self.assertNotEqual(second.previous_hash, '')
        self.assertTrue(verify_audit_chain()['ok'])

        # Exercise the verifier against a simulated privileged bypass in a
        # fresh transaction, then roll the tampered row and DDL back together.
        with transaction.atomic():
            with connection.cursor() as cursor:
                cursor.execute('ALTER TABLE audit_log DISABLE TRIGGER USER')
                cursor.execute(
                    'UPDATE audit_log SET previous_hash = %s WHERE id = %s',
                    ['', str(second.pk)],
                )
                cursor.execute('ALTER TABLE audit_log ENABLE TRIGGER USER')

            with self.assertRaisesRegex(
                AuditChainIntegrityError,
                'Audit chain predecessor mismatch',
            ):
                verify_audit_chain()

            transaction.set_rollback(True)

    def test_timestamp_is_persisted_as_part_of_the_event_digest(self):
        entry = AuditLog.log_action(
            action=AuditAction.SYSTEM,
            entity_type='TIMESTAMP_TEST',
            entity_id='stable-timestamp',
        )
        entry.refresh_from_db()

        import hashlib
        import json

        canonical = json.dumps(
            AuditLog._hash_payload(entry),
            sort_keys=True,
            separators=(',', ':'),
            ensure_ascii=False,
        )
        expected = hashlib.sha256(canonical.encode('utf-8')).hexdigest()

        self.assertIsNotNone(entry.timestamp)
        self.assertEqual(entry.event_hash, expected)

