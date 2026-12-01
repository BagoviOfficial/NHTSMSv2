from datetime import timedelta

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from nht_sacco.apps.audit.models import AuditChainState, AuditLog, SecurityAlert


class SecurityAlertAPIPermissionTests(TestCase):
    def setUp(self):
        AuditChainState.objects.get_or_create(pk=1, defaults={'last_hash': ''})
        User = get_user_model()
        self.admin = User.objects.create_user(
            username='security-admin', email='security-admin@example.test',
            password='Strong-Test-Password-123!', role='SUPER_ADMIN',
        )
        self.member = User.objects.create_user(
            username='ordinary-member', email='member@example.test',
            password='Strong-Test-Password-123!', role='MEMBER',
        )
        now = timezone.now()
        self.alert = SecurityAlert.objects.create(
            dedupe_key='a' * 64,
            category='REPEATED_DENIED_ACCESS',
            severity='HIGH',
            title='Repeated denied access detected',
            summary='Threshold exceeded.',
            actor_id_snapshot='10.0.0.5',
            source_event_ids=[],
            occurrence_count=5,
            first_seen=now - timedelta(minutes=2),
            last_seen=now,
        )
        self.client = APIClient()

    def test_member_cannot_list_security_alerts(self):
        self.client.force_authenticate(self.member)
        response = self.client.get('/api/v1/security-alerts/')
        self.assertEqual(response.status_code, 403)

    def test_super_admin_can_list_security_alerts(self):
        self.client.force_authenticate(self.admin)
        response = self.client.get('/api/v1/security-alerts/')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.data['results']), 1)

    def test_resolve_requires_a_note(self):
        self.client.force_authenticate(self.admin)
        response = self.client.post(
            f'/api/v1/security-alerts/{self.alert.pk}/resolve/', {}, format='json'
        )
        self.assertEqual(response.status_code, 400)

    def test_acknowledgement_records_audit_event(self):
        self.client.force_authenticate(self.admin)
        response = self.client.post(
            f'/api/v1/security-alerts/{self.alert.pk}/acknowledge/', {}, format='json'
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data['status'], 'ACKNOWLEDGED')
        self.assertTrue(AuditLog.objects.filter(
            entity_type='SECURITY_ALERT',
            entity_id=str(self.alert.pk),
        ).exists())
