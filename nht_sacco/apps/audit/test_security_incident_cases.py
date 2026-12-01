from django.core.exceptions import ValidationError
from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from nht_sacco.apps.accounts.models import User, UserRole
from nht_sacco.apps.audit.models import (
    AuditChainState,
    SecurityAlert,
    SecurityAlertSeverity,
    SecurityIncidentCase,
    SecurityIncidentCaseUpdate,
    SecurityIncidentStatus,
)


class SecurityIncidentCaseAPITests(TestCase):
    def setUp(self):
        AuditChainState.objects.get_or_create(pk=1, defaults={'last_hash': ''})
        self.admin = User.objects.create_user(
            username='case-admin',
            email='case-admin@example.test',
            password='Test-password-123!',
            role=UserRole.SUPER_ADMIN,
        )
        self.member = User.objects.create_user(
            username='case-member',
            email='case-member@example.test',
            password='Test-password-123!',
            role=UserRole.MEMBER,
        )
        now = timezone.now()
        self.alert = SecurityAlert.objects.create(
            dedupe_key='a' * 64,
            category='REPEATED_SECURITY_FAILURE',
            severity=SecurityAlertSeverity.CRITICAL,
            title='Repeated security failures',
            summary='Threshold exceeded.',
            source_event_ids=[],
            first_seen=now,
            last_seen=now,
        )
        self.client = APIClient()

    def test_non_admin_cannot_access_security_cases(self):
        self.client.force_authenticate(self.member)
        response = self.client.get('/api/v1/security-cases/')
        self.assertEqual(response.status_code, 403)

    def test_admin_can_create_case_linked_to_alert(self):
        self.client.force_authenticate(self.admin)
        response = self.client.post('/api/v1/security-cases/', {
            'title': 'Investigate repeated authentication failures',
            'summary': 'Review affected accounts and access logs.',
            'severity': 'CRITICAL',
            'priority': 1,
            'alerts': [str(self.alert.pk)],
        }, format='json')

        self.assertEqual(response.status_code, 201, response.data)
        case = SecurityIncidentCase.objects.get(pk=response.data['id'])
        self.assertEqual(case.created_by, self.admin)
        self.assertEqual(list(case.alerts.all()), [self.alert])

    def test_case_status_transition_is_audited_and_invalid_transition_rejected(self):
        case = SecurityIncidentCase.objects.create(
            title='Contain suspicious activity',
            summary='Investigate and contain the reported event.',
            severity='HIGH',
            priority=2,
            created_by=self.admin,
        )
        self.client.force_authenticate(self.admin)

        response = self.client.post(
            f'/api/v1/security-cases/{case.pk}/update_status/',
            {'status': SecurityIncidentStatus.TRIAGE, 'note': 'Initial triage started.'},
            format='json',
        )
        self.assertEqual(response.status_code, 200, response.data)
        case.refresh_from_db()
        self.assertEqual(case.status, SecurityIncidentStatus.TRIAGE)
        self.assertEqual(case.updates.count(), 1)

        response = self.client.post(
            f'/api/v1/security-cases/{case.pk}/update_status/',
            {'status': SecurityIncidentStatus.OPEN, 'note': 'Attempt invalid backwards transition.'},
            format='json',
        )
        self.assertEqual(response.status_code, 409)

    def test_case_timeline_entries_are_immutable(self):
        case = SecurityIncidentCase.objects.create(
            title='Review audit event',
            summary='Preserve evidence and investigate.',
            created_by=self.admin,
        )
        update = case.record_update(self.admin, 'Evidence review commenced.')
        update.notes = 'Altered timeline entry'
        with self.assertRaises(ValidationError):
            update.save()
        with self.assertRaises(ValidationError):
            update.delete()
        with self.assertRaises(ValidationError):
            SecurityIncidentCaseUpdate.objects.filter(pk=update.pk).update(notes='bulk alteration')
        with self.assertRaises(ValidationError):
            SecurityIncidentCaseUpdate.objects.filter(pk=update.pk).delete()
