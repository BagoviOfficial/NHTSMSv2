"""SLA escalation policy for security incident cases.

Only in-app notifications are queued here. External SMS, WhatsApp and email
are deliberately not sent until a separate recipient and delivery policy is
approved and configured.
"""
import logging

from django.conf import settings
from django.db import IntegrityError, transaction
from django.utils import timezone

from nht_sacco.apps.accounts.models import User, UserRole
from nht_sacco.apps.audit.models import (
    AuditAction,
    AuditLog,
    SecurityIncidentCase,
    SecurityIncidentEscalation,
    SecurityIncidentStatus,
)
from nht_sacco.apps.notifications.models import (
    Notification,
    NotificationCategory,
    NotificationChannel,
    NotificationStatus,
)

logger = logging.getLogger(__name__)

ACTIVE_STATUSES = (
    SecurityIncidentStatus.OPEN,
    SecurityIncidentStatus.TRIAGE,
    SecurityIncidentStatus.INVESTIGATING,
    SecurityIncidentStatus.CONTAINED,
)


def _thresholds():
    configured = getattr(settings, 'SECURITY_INCIDENT_ESCALATION_THRESHOLDS', {})
    result = {}
    for priority, values in configured.items():
        cleaned = sorted({int(value) for value in values if int(value) >= 0})
        if cleaned:
            result[int(priority)] = cleaned
    return result


def _recipients(case):
    recipients = set(
        User.objects.filter(
            role=UserRole.SUPER_ADMIN,
            is_active=True,
        ).values_list('pk', flat=True)
    )
    if case.assigned_to_id and case.assigned_to.is_active:
        recipients.add(case.assigned_to_id)
    return User.objects.filter(pk__in=recipients, is_active=True)


def _queue_in_app_notifications(escalation):
    """Queue all recipient notices atomically; never invoke external providers."""
    try:
        with transaction.atomic():
            event = SecurityIncidentEscalation.objects.select_for_update().get(
                pk=escalation.pk
            )
            if event.notification_created_at:
                return 0

            case = event.case
            recipients = list(_recipients(case))
            if not recipients:
                # Do not mark delivery complete when nobody can receive the notice.
                # The scheduled evaluator will retry after an eligible recipient exists.
                error = 'No active escalation recipients are currently eligible.'
                if event.notification_error != error:
                    AuditLog.log_action(
                        action=AuditAction.SYSTEM,
                        entity_type='SECURITY_INCIDENT_ESCALATION_NOTIFICATION',
                        entity_id=event.pk,
                        change_details={
                            'case_reference': case.case_reference,
                            'level': event.level,
                            'result': 'NO_ELIGIBLE_RECIPIENTS',
                            'channel': 'IN_APP',
                        },
                    )
                event.notification_error = error
                event.save(update_fields=['notification_error'])
                logger.warning(
                    'No active recipients for security escalation %s; notification queue will retry.',
                    event.pk,
                )
                return 0

            for recipient in recipients:
                Notification.objects.create(
                    recipient_user=recipient,
                    channel=NotificationChannel.IN_APP,
                    category=NotificationCategory.ACCOUNT,
                    title=f'Security case escalation: {case.case_reference}',
                    message=(
                        f'{case.case_reference} has crossed SLA escalation '
                        f'level {event.level}. Priority P{case.priority}; '
                        f'current status {case.status}. Review the case in '
                        'the Security Incident Centre.'
                    ),
                    status=NotificationStatus.QUEUED,
                )
            event.notification_created_at = timezone.now()
            event.notification_error = ''
            event.save(update_fields=['notification_created_at', 'notification_error'])
            AuditLog.log_action(
                action=AuditAction.SYSTEM,
                entity_type='SECURITY_INCIDENT_ESCALATION_NOTIFICATION',
                entity_id=event.pk,
                change_details={
                    'case_reference': case.case_reference,
                    'level': event.level,
                    'result': 'QUEUED',
                    'channel': 'IN_APP',
                    'recipient_count': len(recipients),
                },
            )
            return len(recipients)
    except Exception as exc:
        logger.exception(
            'Could not queue in-app notifications for security escalation %s.',
            escalation.pk,
        )
        SecurityIncidentEscalation.objects.filter(pk=escalation.pk).update(
            notification_error=str(exc)[:500]
        )
        return 0


def evaluate_security_incident_escalations(now=None):
    """Create one escalation per case/level when its SLA threshold is crossed."""
    if not getattr(settings, 'SECURITY_INCIDENT_ESCALATION_ENABLED', True):
        return {'enabled': False, 'created': 0, 'notifications': 0}

    now = now or timezone.now()
    thresholds = _thresholds()
    created_count = 0
    notification_count = 0

    cases = (
        SecurityIncidentCase.objects
        .filter(status__in=ACTIVE_STATUSES, sla_due_at__isnull=False, sla_due_at__lte=now)
        .select_related('assigned_to')
        .order_by('sla_due_at')
    )

    for case in cases.iterator():
        elapsed_minutes = max(0, int((now - case.sla_due_at).total_seconds() // 60))
        for level, threshold in enumerate(thresholds.get(case.priority, []), start=1):
            if elapsed_minutes < threshold:
                continue
            try:
                with transaction.atomic():
                    locked_case = SecurityIncidentCase.objects.select_for_update().get(pk=case.pk)
                    if locked_case.status not in ACTIVE_STATUSES:
                        break
                    event, created = SecurityIncidentEscalation.objects.get_or_create(
                        case=locked_case,
                        level=level,
                        defaults={
                            'threshold_minutes': threshold,
                            'overdue_minutes': elapsed_minutes,
                        },
                    )
                    if created:
                        AuditLog.log_action(
                            action=AuditAction.SYSTEM,
                            entity_type='SECURITY_INCIDENT_ESCALATION',
                            entity_id=event.pk,
                            change_details={
                                'case_reference': locked_case.case_reference,
                                'priority': locked_case.priority,
                                'level': level,
                                'threshold_minutes': threshold,
                                'overdue_minutes': elapsed_minutes,
                            },
                        )
                        created_count += 1
                if event.notification_created_at is None:
                    notification_count += _queue_in_app_notifications(event)
            except IntegrityError:
                # Concurrent workers may race on the unique case/level constraint.
                continue


    return {
        'enabled': True,
        'created': created_count,
        'notifications': notification_count,
    }
