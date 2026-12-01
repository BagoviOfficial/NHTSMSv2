"""Threshold-based security alert evaluation over the immutable audit stream."""
import hashlib
from collections import defaultdict
from datetime import timedelta

from django.db.models import Q
from django.utils import timezone

from .models import (
    AuditLog, AuditOutcome, SecurityAlert, SecurityAlertSeverity,
)


WINDOW_MINUTES = 10
DENIAL_THRESHOLD = 5
FAILURE_THRESHOLD = 5


def _dedupe_key(category, actor_key, entity_type, bucket):
    raw = f'{category}|{actor_key}|{entity_type}|{bucket}'
    return hashlib.sha256(raw.encode('utf-8')).hexdigest()


def evaluate_security_alerts(now=None):
    """Create/update deduplicated alerts; never mutates source audit records."""
    now = now or timezone.now()
    window_start = now - timedelta(minutes=WINDOW_MINUTES)
    events = list(
        AuditLog.objects.filter(timestamp__gte=window_start)
        .filter(Q(outcome=AuditOutcome.DENIED) | Q(outcome=AuditOutcome.FAILED))
        .order_by('timestamp')[:1000]
    )
    grouped = defaultdict(list)
    for event in events:
        category = 'REPEATED_DENIED_ACCESS' if event.outcome == AuditOutcome.DENIED else 'REPEATED_SECURITY_FAILURE'
        actor_key = str(event.actor_id) if event.actor_id else (event.ip_address or 'unknown')
        grouped[(category, actor_key, event.entity_type)].append(event)

    created_or_updated = 0
    bucket = int(now.timestamp() // (WINDOW_MINUTES * 60))
    for (category, actor_key, entity_type), rows in grouped.items():
        threshold = DENIAL_THRESHOLD if category == 'REPEATED_DENIED_ACCESS' else FAILURE_THRESHOLD
        if len(rows) < threshold:
            continue
        dedupe = _dedupe_key(category, actor_key, entity_type, bucket)
        severity = SecurityAlertSeverity.HIGH if category == 'REPEATED_DENIED_ACCESS' else SecurityAlertSeverity.CRITICAL
        SecurityAlert.objects.update_or_create(
            dedupe_key=dedupe,
            defaults={
                'category': category,
                'severity': severity,
                'title': 'Repeated denied access detected' if category == 'REPEATED_DENIED_ACCESS' else 'Repeated security failures detected',
                'summary': f'{len(rows)} {category.lower().replace("_", " ")} events were recorded within {WINDOW_MINUTES} minutes for {entity_type or "unspecified activity"}.',
                'actor_id_snapshot': actor_key,
                'source_event_ids': [str(row.pk) for row in rows[-100:]],
                'occurrence_count': len(rows),
                'first_seen': rows[0].timestamp,
                'last_seen': rows[-1].timestamp,
            },
        )
        created_or_updated += 1

    # Privilege elevations are high-value signals and alert immediately.
    elevations = AuditLog.objects.filter(
        timestamp__gte=window_start,
        change_details__privilege_elevation=True,
    ).order_by('timestamp')[:100]
    for event in elevations:
        dedupe = hashlib.sha256(f'PRIVILEGE_ELEVATION|{event.pk}'.encode()).hexdigest()
        SecurityAlert.objects.get_or_create(
            dedupe_key=dedupe,
            defaults={
                'category': 'PRIVILEGE_ELEVATION',
                'severity': SecurityAlertSeverity.CRITICAL,
                'title': 'Privileged role assignment detected',
                'summary': 'An audit event records an account privilege elevation. Review the actor, target and before-and-after role details in the audit record.',
                'actor_id_snapshot': str(event.actor_id or ''),
                'source_event_ids': [str(event.pk)],
                'occurrence_count': 1,
                'first_seen': event.timestamp,
                'last_seen': event.timestamp,
            },
        )
        created_or_updated += 1

    return {'events_examined': len(events), 'alerts_created_or_updated': created_or_updated}
