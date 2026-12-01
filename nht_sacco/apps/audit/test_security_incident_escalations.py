from datetime import timedelta
from unittest.mock import patch

from django.test import TestCase, override_settings
from django.utils import timezone

from nht_sacco.apps.accounts.models import User, UserRole
from nht_sacco.apps.audit.models import (
    AuditChainState,
    AuditLog,
    SecurityIncidentCase,
    SecurityIncidentEscalation,
    SecurityIncidentStatus,
)
from nht_sacco.apps.audit.incident_escalation import evaluate_security_incident_escalations
from nht_sacco.apps.notifications.models import Notification, NotificationChannel


class SecurityIncidentEscalationTests(TestCase):
    def setUp(self):
        AuditChainState.objects.get_or_create(pk=1, defaults={'last_hash': ''})
        self.admin = User.objects.create_user(
            username='sla-admin',
            email='sla-admin@example.test',
            password='Test-password-123!',
            role=UserRole.SUPER_ADMIN,
        )
        self.assignee = User.objects.create_user(
            username='sla-assignee',
            email='sla-assignee@example.test',
            password='Test-password-123!',
            role=UserRole.COMPLIANCE_OFFICER,
        )
        self.now = timezone.now()
        self.case = SecurityIncidentCase.objects.create(
            title='Overdue security incident',
            summary='Investigate the security alert.',
            priority=1,
            status=SecurityIncidentStatus.INVESTIGATING,
            created_by=self.admin,
            assigned_to=self.assignee,
            sla_due_at=self.now - timedelta(minutes=20),
        )

    @override_settings(SECURITY_INCIDENT_ESCALATION_ENABLED=True,
                       SECURITY_INCIDENT_ESCALATION_THRESHOLDS={1: [0, 15, 60]})
    def test_due_thresholds_create_deduplicated_escalations_and_in_app_notices(self):
        first = evaluate_security_incident_escalations(now=self.now)
        second = evaluate_security_incident_escalations(now=self.now + timedelta(minutes=1))

        self.assertEqual(first['created'], 2)
        self.assertEqual(second['created'], 0)
        self.assertEqual(
            SecurityIncidentEscalation.objects.filter(case=self.case).count(), 2
        )
        self.assertEqual(
            Notification.objects.filter(
                recipient_user__in=[self.admin, self.assignee],
                channel=NotificationChannel.IN_APP,
            ).count(),
            4,
        )
        notification_audits = AuditLog.objects.filter(
            entity_type='SECURITY_INCIDENT_ESCALATION_NOTIFICATION',
            change_details__result='QUEUED',
        )
        self.assertEqual(notification_audits.count(), 2)
        self.assertEqual(
            notification_audits.first().change_details['recipient_count'],
            2,
        )

    @override_settings(SECURITY_INCIDENT_ESCALATION_ENABLED=False)
    def test_policy_can_disable_escalation(self):
        result = evaluate_security_incident_escalations(now=self.now)
        self.assertFalse(result['enabled'])
        self.assertEqual(result['created'], 0)

    @override_settings(SECURITY_INCIDENT_ESCALATION_ENABLED=True,
                       SECURITY_INCIDENT_ESCALATION_THRESHOLDS={1: [0]})
    def test_closed_case_is_not_escalated(self):
        self.case.status = SecurityIncidentStatus.CLOSED
        self.case.save(update_fields=['status', 'updated_at'])
        result = evaluate_security_incident_escalations(now=self.now)
        self.assertEqual(result['created'], 0)

    @override_settings(SECURITY_INCIDENT_ESCALATION_ENABLED=True,
                       SECURITY_INCIDENT_ESCALATION_THRESHOLDS={1: [0]})
    def test_notification_failure_does_not_erase_escalation_record(self):
        with patch(
            'nht_sacco.apps.audit.incident_escalation.Notification.objects.create',
            side_effect=RuntimeError('notification store unavailable'),
        ):
            result = evaluate_security_incident_escalations(now=self.now)

        self.assertEqual(result['created'], 1)
        self.assertEqual(SecurityIncidentEscalation.objects.filter(case=self.case).count(), 1)
        event = SecurityIncidentEscalation.objects.get(case=self.case)
        self.assertFalse(event.notification_created_at)
        self.assertIn('notification store unavailable', event.notification_error)


    @override_settings(SECURITY_INCIDENT_ESCALATION_ENABLED=True,
                       SECURITY_INCIDENT_ESCALATION_THRESHOLDS={1: [0]})
    def test_missing_recipients_do_not_mark_notice_complete_and_are_retried(self):
        User.objects.filter(pk__in=[self.admin.pk, self.assignee.pk]).update(is_active=False)

        first = evaluate_security_incident_escalations(now=self.now)
        event = SecurityIncidentEscalation.objects.get(case=self.case)

        self.assertEqual(first['created'], 1)
        self.assertIsNone(event.notification_created_at)
        self.assertIn('No active escalation recipients', event.notification_error)
        self.assertEqual(Notification.objects.filter(channel=NotificationChannel.IN_APP).count(), 0)

        User.objects.filter(pk=self.assignee.pk).update(is_active=True)
        second = evaluate_security_incident_escalations(now=self.now + timedelta(minutes=1))
        event.refresh_from_db()

        self.assertEqual(second['created'], 0)
        self.assertIsNotNone(event.notification_created_at)
        self.assertEqual(event.notification_error, '')
        self.assertEqual(
            Notification.objects.filter(
                recipient_user=self.assignee,
                channel=NotificationChannel.IN_APP,
            ).count(),
            1,
        )
        no_recipient_audits = AuditLog.objects.filter(
            entity_type='SECURITY_INCIDENT_ESCALATION_NOTIFICATION',
            change_details__result='NO_ELIGIBLE_RECIPIENTS',
        )
        self.assertEqual(no_recipient_audits.count(), 1)


class SecurityIncidentEscalationScheduleTests(TestCase):
    def test_celery_beat_registers_incident_sla_evaluator_every_five_minutes(self):
        from django.conf import settings

        entry = settings.CELERY_BEAT_SCHEDULE.get('security-incident-sla-escalation')
        self.assertIsNotNone(entry)
        self.assertEqual(
            entry['task'],
            'nht_sacco.apps.audit.tasks.task_escalate_security_incident_cases',
        )
        self.assertEqual(entry['schedule'], 300.0)
