import hashlib
import json
import uuid

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models, transaction
from django.utils import timezone
from django.utils.translation import gettext_lazy as _


class AuditAction(models.TextChoices):
    LOGIN = 'LOGIN', _('User Login')
    LOGOUT = 'LOGOUT', _('User Logout')
    VIEW = 'VIEW', _('Record Accessed / Viewed')
    CREATE = 'CREATE', _('Record Created')
    UPDATE = 'UPDATE', _('Record Updated')
    DELETE = 'DELETE', _('Record Deleted')
    APPROVE = 'APPROVE', _('Workflow Approved')
    REJECT = 'REJECT', _('Workflow Rejected')
    PAYMENT = 'PAYMENT', _('Payment Processed')
    REVERSAL = 'REVERSAL', _('Financial Reversal')
    EXPORT = 'EXPORT', _('Data Export')
    SYSTEM = 'SYSTEM', _('System / Background Operation')


class AuditOutcome(models.TextChoices):
    SUCCESS = 'SUCCESS', _('Success')
    FAILED = 'FAILED', _('Failed')
    DENIED = 'DENIED', _('Access Denied')


class AuditChainState(models.Model):
    """Serialises audit writes so each event extends one ordered hash chain."""
    id = models.PositiveSmallIntegerField(primary_key=True, default=1, editable=False)
    last_hash = models.CharField(max_length=64, blank=True, default='')
    last_event_id = models.UUIDField(null=True, blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'audit_chain_state'


class AuditLogQuerySet(models.QuerySet):
    def update(self, **kwargs):
        raise ValidationError(_('Audit log entries cannot be bulk-updated.'))

    def delete(self):
        raise ValidationError(_('Audit log entries cannot be bulk-deleted.'))

    def bulk_create(self, *args, **kwargs):
        raise ValidationError(_('Audit log entries must be created through the chained audit writer.'))

    def bulk_update(self, *args, **kwargs):
        raise ValidationError(_('Audit log entries cannot be bulk-updated.'))


class AuditLog(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name='audit_actions'
    )
    actor_username = models.CharField(max_length=150, blank=True)
    action = models.CharField(max_length=30, choices=AuditAction.choices, db_index=True)
    entity_type = models.CharField(max_length=100, db_index=True)
    entity_id = models.CharField(max_length=100, db_index=True)
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    user_agent = models.TextField(blank=True)
    change_details = models.JSONField(default=dict, blank=True)
    outcome = models.CharField(max_length=20, choices=AuditOutcome.choices, default=AuditOutcome.SUCCESS)
    timestamp = models.DateTimeField(default=timezone.now, editable=False, db_index=True)
    previous_hash = models.CharField(max_length=64, blank=True, default='')
    event_hash = models.CharField(max_length=64, blank=True, default='')

    objects = AuditLogQuerySet.as_manager()

    class Meta:
        db_table = 'audit_log'
        verbose_name = _('Audit Log Entry')
        verbose_name_plural = _('Audit Log Entries')
        ordering = ['-timestamp', '-id']
        indexes = [
            models.Index(fields=['entity_type', 'entity_id']),
            models.Index(fields=['action', 'timestamp']),
        ]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(event_hash__regex=r'^[0-9a-f]{64}$'),
                name='audit_event_hash_sha256'
            ),
            models.CheckConstraint(
                condition=models.Q(previous_hash='') | models.Q(previous_hash__regex=r'^[0-9a-f]{64}$'),
                name='audit_previous_hash_sha256'
            ),
        ]

    @staticmethod
    def _hash_payload(instance):
        return {
            'id': str(instance.pk),
            'actor_id': str(instance.actor_id) if instance.actor_id else None,
            'actor_username': instance.actor_username,
            'action': instance.action,
            'entity_type': instance.entity_type,
            'entity_id': instance.entity_id,
            'ip_address': instance.ip_address,
            'user_agent': instance.user_agent,
            'change_details': instance.change_details or {},
            'outcome': instance.outcome,
            'timestamp': instance.timestamp.isoformat(),
            'previous_hash': instance.previous_hash,
        }

    @classmethod
    def log_action(cls, actor=None, action=AuditAction.SYSTEM, entity_type='SYSTEM', entity_id='', outcome=AuditOutcome.SUCCESS, notes='', ip_address=None, change_details=None, user_agent=''):
        details = dict(change_details or {})
        if notes:
            details['notes'] = notes
        return cls.objects.create(
            actor=actor,
            actor_username=actor.username if actor else 'SYSTEM',
            action=action,
            entity_type=entity_type,
            entity_id=str(entity_id) if entity_id else '',
            ip_address=ip_address,
            user_agent=user_agent or '',
            outcome=outcome,
            change_details=details
        )

    def __str__(self):
        actor_name = self.actor_username or (self.actor.username if self.actor else 'SYSTEM')
        return f"[{self.timestamp:%Y-%m-%d %H:%M:%S}] {actor_name} - {self.action} on {self.entity_type}:{self.entity_id} ({self.outcome})"

    def clean(self):
        if not self._state.adding:
            raise ValidationError(_('Audit log entries are immutable and cannot be modified.'))

    def save(self, *args, **kwargs):
        if not self._state.adding:
            raise ValidationError(_('Audit log entries are immutable and cannot be updated.'))
        if self.actor and not self.actor_username:
            self.actor_username = self.actor.username
        if not self.timestamp:
            self.timestamp = timezone.now()

        with transaction.atomic():
            # The singleton row is created by the migration. Locking it serialises
            # writers and avoids two concurrent events sharing the same predecessor.
            state = AuditChainState.objects.select_for_update().get(pk=1)
            self.previous_hash = state.last_hash
            canonical = json.dumps(
                self._hash_payload(self),
                sort_keys=True,
                separators=(',', ':'),
                ensure_ascii=False,
            )
            self.event_hash = hashlib.sha256(canonical.encode('utf-8')).hexdigest()
            super().save(*args, **kwargs)
            state.last_hash = self.event_hash
            state.last_event_id = self.pk
            state.save(update_fields=['last_hash', 'last_event_id', 'updated_at'])

    def delete(self, *args, **kwargs):
        raise ValidationError(_('Audit log entries are permanent and cannot be deleted.'))



class SecurityAlertSeverity(models.TextChoices):
    MEDIUM = 'MEDIUM', _('Medium')
    HIGH = 'HIGH', _('High')
    CRITICAL = 'CRITICAL', _('Critical')


class SecurityAlertStatus(models.TextChoices):
    OPEN = 'OPEN', _('Open')
    ACKNOWLEDGED = 'ACKNOWLEDGED', _('Acknowledged')
    RESOLVED = 'RESOLVED', _('Resolved')


class SecurityAlert(models.Model):
    """Deduplicated security signal derived from immutable audit events."""
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    dedupe_key = models.CharField(max_length=64, unique=True)
    category = models.CharField(max_length=64, db_index=True)
    severity = models.CharField(max_length=16, choices=SecurityAlertSeverity.choices, default=SecurityAlertSeverity.HIGH, db_index=True)
    status = models.CharField(max_length=20, choices=SecurityAlertStatus.choices, default=SecurityAlertStatus.OPEN, db_index=True)
    title = models.CharField(max_length=200)
    summary = models.TextField()
    actor_id_snapshot = models.CharField(max_length=64, blank=True, default='')
    source_event_ids = models.JSONField(default=list, blank=True)
    occurrence_count = models.PositiveIntegerField(default=1)
    first_seen = models.DateTimeField()
    last_seen = models.DateTimeField()
    acknowledged_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT, related_name='acknowledged_security_alerts')
    acknowledged_at = models.DateTimeField(null=True, blank=True)
    resolved_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT, related_name='resolved_security_alerts')
    resolved_at = models.DateTimeField(null=True, blank=True)
    resolution_note = models.CharField(max_length=500, blank=True, default='')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-last_seen']
        indexes = [
            models.Index(fields=['status', 'severity', 'last_seen'], name='audit_secur_status_1b6d1f_idx'),
            models.Index(fields=['category', 'last_seen'], name='audit_secur_categor_0d57e4_idx'),
        ]

    def acknowledge(self, user):
        if self.status == SecurityAlertStatus.RESOLVED:
            raise ValidationError(_('A resolved alert cannot be acknowledged.'))
        if self.status == SecurityAlertStatus.ACKNOWLEDGED:
            return self
        previous_status = self.status
        self.status = SecurityAlertStatus.ACKNOWLEDGED
        self.acknowledged_by = user
        self.acknowledged_at = timezone.now()
        self.save(update_fields=['status', 'acknowledged_by', 'acknowledged_at', 'updated_at'])
        AuditLog.log_action(
            actor=user, action=AuditAction.UPDATE, entity_type='SECURITY_ALERT',
            entity_id=self.pk, change_details={'transition': 'ACKNOWLEDGED', 'previous_status': previous_status},
        )
        return self

    def resolve(self, user, note=''):
        if self.status == SecurityAlertStatus.RESOLVED:
            return self
        previous_status = self.status
        self.status = SecurityAlertStatus.RESOLVED
        self.resolved_by = user
        self.resolved_at = timezone.now()
        self.resolution_note = (note or '')[:500]
        self.save(update_fields=['status', 'resolved_by', 'resolved_at', 'resolution_note', 'updated_at'])
        AuditLog.log_action(
            actor=user, action=AuditAction.UPDATE, entity_type='SECURITY_ALERT',
            entity_id=self.pk, change_details={'transition': 'RESOLVED', 'previous_status': previous_status, 'resolution_note': self.resolution_note},
        )
        return self


from django.core.exceptions import ValidationError


class SecurityIncidentStatus(models.TextChoices):
    OPEN = 'OPEN', _('Open')
    TRIAGE = 'TRIAGE', _('Triage')
    INVESTIGATING = 'INVESTIGATING', _('Investigating')
    CONTAINED = 'CONTAINED', _('Contained')
    RESOLVED = 'RESOLVED', _('Resolved')
    CLOSED = 'CLOSED', _('Closed')


class SecurityIncidentPriority(models.IntegerChoices):
    P1 = 1, _('P1 - Critical')
    P2 = 2, _('P2 - High')
    P3 = 3, _('P3 - Medium')
    P4 = 4, _('P4 - Low')


class SecurityIncidentCase(models.Model):
    """Tracked response case linking security alerts to accountable actions."""
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    case_reference = models.CharField(max_length=32, unique=True, blank=True, db_index=True)
    title = models.CharField(max_length=200)
    summary = models.TextField()
    severity = models.CharField(max_length=16, choices=SecurityAlertSeverity.choices, default=SecurityAlertSeverity.HIGH)
    priority = models.PositiveSmallIntegerField(choices=SecurityIncidentPriority.choices, default=SecurityIncidentPriority.P2)
    status = models.CharField(max_length=20, choices=SecurityIncidentStatus.choices, default=SecurityIncidentStatus.OPEN, db_index=True)
    alerts = models.ManyToManyField(SecurityAlert, blank=True, related_name='incident_cases')
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='created_security_cases')
    assigned_to = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True, related_name='assigned_security_cases')
    sla_due_at = models.DateTimeField(null=True, blank=True)
    containment_notes = models.TextField(blank=True, default='')
    root_cause = models.TextField(blank=True, default='')
    resolution_summary = models.TextField(blank=True, default='')
    opened_at = models.DateTimeField(default=timezone.now)
    resolved_at = models.DateTimeField(null=True, blank=True)
    closed_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['status', 'priority', 'created_at'], name='audit_case_status_prio_idx'),
        ]

    def save(self, *args, **kwargs):
        if not self.case_reference:
            self.case_reference = f"SEC-{timezone.now():%Y%m%d}-{uuid.uuid4().hex[:8].upper()}"
        super().save(*args, **kwargs)

    def record_update(self, author, notes, *, new_status=None, update_type='NOTE'):
        clean_notes = (notes or '').strip()
        if not clean_notes:
            raise ValidationError(_('A case update note is required.'))
        allowed = {
            SecurityIncidentStatus.OPEN: {SecurityIncidentStatus.TRIAGE, SecurityIncidentStatus.INVESTIGATING, SecurityIncidentStatus.CLOSED},
            SecurityIncidentStatus.TRIAGE: {SecurityIncidentStatus.INVESTIGATING, SecurityIncidentStatus.CONTAINED, SecurityIncidentStatus.CLOSED},
            SecurityIncidentStatus.INVESTIGATING: {SecurityIncidentStatus.CONTAINED, SecurityIncidentStatus.RESOLVED, SecurityIncidentStatus.CLOSED},
            SecurityIncidentStatus.CONTAINED: {SecurityIncidentStatus.INVESTIGATING, SecurityIncidentStatus.RESOLVED, SecurityIncidentStatus.CLOSED},
            SecurityIncidentStatus.RESOLVED: {SecurityIncidentStatus.CLOSED, SecurityIncidentStatus.INVESTIGATING},
            SecurityIncidentStatus.CLOSED: set(),
        }
        previous = self.status
        if new_status and new_status != previous and new_status not in allowed.get(previous, set()):
            raise ValidationError(_('This security case status transition is not permitted.'))
        with transaction.atomic():
            if new_status and new_status != previous:
                self.status = new_status
                now = timezone.now()
                if new_status == SecurityIncidentStatus.RESOLVED:
                    self.resolved_at = now
                elif new_status == SecurityIncidentStatus.CLOSED:
                    self.closed_at = now
                elif previous in (SecurityIncidentStatus.RESOLVED, SecurityIncidentStatus.CLOSED):
                    self.resolved_at = None
                    self.closed_at = None
                self.save(update_fields=['status', 'resolved_at', 'closed_at', 'updated_at'])
            update = SecurityIncidentCaseUpdate.objects.create(
                case=self, author=author, notes=clean_notes,
                update_type=update_type, previous_status=previous,
                new_status=self.status,
            )
            AuditLog.log_action(
                actor=author, action=AuditAction.UPDATE,
                entity_type='SECURITY_INCIDENT_CASE', entity_id=self.case_reference,
                change_details={
                    'update_id': str(update.pk), 'update_type': update_type,
                    'previous_status': previous, 'new_status': self.status,
                },
            )
        return update


class SecurityIncidentCaseUpdateQuerySet(models.QuerySet):
    def update(self, **kwargs):
        raise ValidationError(_('Security incident timeline entries cannot be bulk-updated.'))

    def delete(self):
        raise ValidationError(_('Security incident timeline entries cannot be bulk-deleted.'))

    def bulk_create(self, *args, **kwargs):
        raise ValidationError(_('Security incident timeline entries must be created individually.'))

    def bulk_update(self, *args, **kwargs):
        raise ValidationError(_('Security incident timeline entries cannot be bulk-updated.'))


class SecurityIncidentCaseUpdate(models.Model):
    """Append-only response timeline entry."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    case = models.ForeignKey(SecurityIncidentCase, on_delete=models.PROTECT, related_name='updates')
    author = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    notes = models.TextField()
    update_type = models.CharField(max_length=24, default='NOTE')
    previous_status = models.CharField(max_length=20, blank=True, default='')
    new_status = models.CharField(max_length=20, blank=True, default='')
    created_at = models.DateTimeField(auto_now_add=True)

    objects = SecurityIncidentCaseUpdateQuerySet.as_manager()

    class Meta:
        ordering = ['created_at']

    def save(self, *args, **kwargs):
        if not self._state.adding:
            raise ValidationError(_('Security incident timeline entries are immutable.'))
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError(_('Security incident timeline entries cannot be deleted.'))



class SecurityIncidentEscalation(models.Model):
    """Idempotent record that a case crossed a configured SLA escalation threshold."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    case = models.ForeignKey(
        SecurityIncidentCase,
        on_delete=models.PROTECT,
        related_name='escalations',
    )
    level = models.PositiveSmallIntegerField()
    threshold_minutes = models.PositiveIntegerField()
    overdue_minutes = models.PositiveIntegerField()
    triggered_at = models.DateTimeField(default=timezone.now, editable=False)
    notification_created_at = models.DateTimeField(null=True, blank=True)
    notification_error = models.CharField(max_length=500, blank=True, default='')

    class Meta:
        ordering = ['triggered_at', 'level']
        constraints = [
            models.UniqueConstraint(
                fields=['case', 'level'],
                name='audit_case_escalation_level_uniq',
            ),
        ]
        indexes = [
            models.Index(fields=['notification_created_at', 'triggered_at'], name='audit_escal_notify_idx'),
        ]

    def __str__(self):
        return f'{self.case.case_reference} escalation L{self.level}'
