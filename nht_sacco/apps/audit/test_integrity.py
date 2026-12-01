from io import StringIO

from django.core.exceptions import ValidationError
from django.core.management import call_command
from django.test import TestCase

from nht_sacco.apps.audit.models import AuditAction, AuditChainState, AuditLog


class AuditChainIntegrityTests(TestCase):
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
