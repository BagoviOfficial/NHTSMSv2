# Security Incident SLA Escalation

Phase XVIII adds scheduled, idempotent escalation for security incident cases.

## Policy

The Celery Beat task `nht_sacco.apps.audit.tasks.task_escalate_security_incident_cases`
runs every five minutes. It evaluates cases in OPEN, TRIAGE, INVESTIGATING or
CONTAINED status with an SLA due time that has passed. RESOLVED and CLOSED
cases are excluded.

Thresholds are measured in minutes after `sla_due_at`:

| Priority | Level 1 | Level 2 | Level 3 |
|---|---:|---:|---:|
| P1 | At due time | 15 minutes overdue | 60 minutes overdue |
| P2 | At due time | 30 minutes overdue | 120 minutes overdue |
| P3 | At due time | 120 minutes overdue | 480 minutes overdue |
| P4 | At due time | 1,440 minutes overdue | 2,880 minutes overdue |

The application timezone is `Africa/Nairobi`; SLA timestamps are timezone-aware.
The thresholds are deployment-configurable through
`SECURITY_INCIDENT_ESCALATION_THRESHOLDS` in Django settings. Set
`SECURITY_INCIDENT_ESCALATION_ENABLED=False` to suspend evaluation.

## Recipients and delivery

Each escalation is persisted with a unique (case, level) constraint, making
repeated and concurrent task execution idempotent. The assigned active user
and active Super Administrators receive in-app notification records. No SMS,
WhatsApp or email is sent by this phase: those channels require an approved
recipient policy, privacy review, provider configuration and delivery testing.

Escalation persistence and audit-chain recording are committed independently
of notification queuing. A notification queue failure is recorded against the
escalation and retried on subsequent scheduled runs; it does not change case
status or erase the escalation event.

## Audit evidence

Notification queue outcomes are written to the chained audit log as
`SECURITY_INCIDENT_ESCALATION_NOTIFICATION` system events. Successful queue
events record the case reference, escalation level, in-app channel and recipient
count; they do not record recipient names, email addresses, phone numbers or
message bodies. The first transition into a no-eligible-recipient state is also
recorded. Repeated five-minute retries with the same condition do not create
duplicate audit entries.

These records prove that the application queued or could not queue an in-app
notice; they do not prove that a person viewed or acknowledged it.

## Operations

- Confirm Celery workers and Beat are running and using the same production
  settings and Redis broker.
- Monitor logs for `Security incident SLA evaluation failed` and notification
  queue failures.
- Check the `SecurityIncidentEscalation` records for threshold history and
  `notification_created_at` for queue completion.
- Confirm operational ownership of SLA due-time entry and review threshold
  suitability before enabling external delivery.

## Verification boundary

Regression tests cover threshold crossing, deduplication, disabled policy,
closed-case exclusion and notification-store failure. Test execution,
PostgreSQL concurrency, Celery Beat runtime and browser notification display
must be verified by CI and deployment checks; this change does not claim those
checks have passed.
