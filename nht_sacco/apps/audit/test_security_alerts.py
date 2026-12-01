from datetime import timedelta

from django.test import TestCase
from django.utils import timezone

from .models import AuditAction, AuditChainState, AuditLog, AuditOutcome, SecurityAlert
from .security_alerts import evaluate_security_alerts


class SecurityAlertEvaluationTests(TestCase):
    def setUp(self):
        AuditChainState.objects.get_or_create(pk=1, defaults={'last_hash': ''})

    def _event(self, outcome=AuditOutcome.DENIED, details=None, entity_type='PRIVILEGED_HTTP_ACTIVITY'):
        return AuditLog.log_action(
            action=AuditAction.SYSTEM,
            entity_type=entity_type,
            entity_id='test-event',
            outcome=outcome,
            change_details=details or {},
        )

    def test_threshold_creates_high_alert(self):
        for _ in range(5):
            self._event()
        result = evaluate_security_alerts()
        alert = SecurityAlert.objects.get(category='REPEATED_DENIED_ACCESS')
        self.assertEqual(alert.occurrence_count, 5)
        self.assertEqual(alert.severity, 'HIGH')
        self.assertEqual(result['events_examined'], 5)

    def test_below_threshold_does_not_alert(self):
        for _ in range(4):
            self._event()
        evaluate_security_alerts()
        self.assertFalse(SecurityAlert.objects.exists())

    def test_repeated_evaluation_deduplicates_within_time_bucket(self):
        for _ in range(5):
            self._event()
        evaluate_security_alerts()
        evaluate_security_alerts()
        self.assertEqual(SecurityAlert.objects.filter(category='REPEATED_DENIED_ACCESS').count(), 1)

    def test_privilege_elevation_alerts_immediately(self):
        self._event(
            outcome=AuditOutcome.SUCCESS,
            details={'privilege_elevation': True, 'previous_role': 'MEMBER', 'new_role': 'SUPER_ADMIN'},
            entity_type='USER_ROLE_ASSIGNMENT',
        )
        evaluate_security_alerts()
        alert = SecurityAlert.objects.get(category='PRIVILEGE_ELEVATION')
        self.assertEqual(alert.severity, 'CRITICAL')

    def test_acknowledgement_and_resolution_lifecycle(self):
        for _ in range(5):
            self._event()
        evaluate_security_alerts()
        alert = SecurityAlert.objects.get(category='REPEATED_DENIED_ACCESS')
        # Lifecycle fields are intentionally explicit; state transitions are tested
        # through the model methods with an authenticated test account.
        from django.contrib.auth import get_user_model
        user = get_user_model().objects.create_user(username='security-reviewer', password='test-password')
        alert.acknowledge(user)
        self.assertEqual(alert.status, 'ACKNOWLEDGED')
        alert.resolve(user, 'Reviewed and contained.')
        self.assertEqual(alert.status, 'RESOLVED')
        self.assertEqual(alert.resolution_note, 'Reviewed and contained.')
