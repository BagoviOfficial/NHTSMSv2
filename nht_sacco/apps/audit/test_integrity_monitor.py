from unittest.mock import patch

from django.test import SimpleTestCase

from .integrity import AuditChainIntegrityError
from .tasks import task_verify_audit_chain_integrity


class AuditChainIntegrityTaskTests(SimpleTestCase):
    @patch('nht_sacco.apps.audit.tasks.verify_audit_chain')
    def test_successful_check_returns_verification_summary(self, verifier):
        verifier.return_value = {
            'ok': True,
            'events_checked': 12,
            'head_hash': 'a' * 64,
            'last_event_id': 'event-id',
        }

        result = task_verify_audit_chain_integrity()

        self.assertTrue(result['ok'])
        self.assertEqual(result['events_checked'], 12)

    @patch('nht_sacco.apps.audit.tasks.verify_audit_chain')
    def test_integrity_failure_is_reported_without_audit_chain_write(self, verifier):
        verifier.side_effect = AuditChainIntegrityError(
            'Audit event hash mismatch at event test-id.'
        )

        result = task_verify_audit_chain_integrity()

        self.assertFalse(result['ok'])
        self.assertIn('hash mismatch', result['error'])

    @patch('nht_sacco.apps.audit.tasks.verify_audit_chain')
    def test_unexpected_verifier_failure_returns_generic_failure(self, verifier):
        verifier.side_effect = RuntimeError('database connection detail')

        result = task_verify_audit_chain_integrity()

        self.assertFalse(result['ok'])
        self.assertEqual(result['error'], 'Integrity verifier could not complete.')

from django.test import TestCase

from .integrity import verify_audit_chain
from .models import AuditAction, AuditChainState, AuditLog


class AuditChainVerifierTests(TestCase):
    def setUp(self):
        AuditChainState.objects.get_or_create(pk=1, defaults={'last_hash': ''})

    def test_verifier_accepts_valid_chain(self):
        event = AuditLog.log_action(
            action=AuditAction.SYSTEM,
            entity_type='INTEGRITY_TEST',
            entity_id='valid-chain',
        )

        result = verify_audit_chain()

        self.assertTrue(result['ok'])
        self.assertEqual(result['events_checked'], 1)
        self.assertEqual(result['last_event_id'], str(event.pk))

    def test_verifier_rejects_mismatched_chain_head(self):
        AuditLog.log_action(
            action=AuditAction.SYSTEM,
            entity_type='INTEGRITY_TEST',
            entity_id='head-mismatch',
        )
        state = AuditChainState.objects.get(pk=1)
        state.last_hash = '0' * 64
        state.save(update_fields=['last_hash', 'updated_at'])

        with self.assertRaises(AuditChainIntegrityError):
            verify_audit_chain()
