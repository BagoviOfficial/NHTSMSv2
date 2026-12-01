# NHT-SMS Security Operations — Audit Integrity Monitoring

## Audit-chain verification

Run the read-only verifier:

```bash
python manage.py verify_audit_chain
```

The command exits unsuccessfully if an event predecessor, event hash, or stored chain head does not match. It never repairs or rewrites audit records.

## Scheduled monitoring

Celery Beat schedules `nht_sacco.apps.audit.tasks.task_verify_audit_chain_integrity` every five minutes. A successful run emits an `AUDIT_CHAIN_INTEGRITY_OK` operational log record. A failed verification emits a CRITICAL `AUDIT_CHAIN_INTEGRITY_FAILURE` record; an unexpected verifier/runtime failure emits `AUDIT_CHAIN_INTEGRITY_CHECK_FAILED`.

**Operational requirement:** configure the deployment's central log collector or monitoring platform to alert on both failure signals and retain them outside the application database. The task deliberately does not create a `SecurityAlert` or append an `AuditLog` event when the chain is invalid: writing a finding into the same potentially compromised chain would not provide an independent integrity signal.

## Response procedure

1. Preserve application, database, host and backup logs before attempting remediation.
2. Restrict privileged database access and suspend non-essential administrative changes while the event is assessed.
3. Run `verify_audit_chain` manually and retain its output with the incident record.
4. Compare the affected event range and chain head against independently retained backups or externally anchored checkpoints.
5. Do not automatically rebuild hashes or rewrite audit history. Any recovery must follow an approved evidence-preservation and change-control process.
6. Confirm the monitoring alert was received by an operator and record the investigation outcome in the approved incident-management process.

## Verification boundaries

This monitor detects inconsistencies when it runs; it does not prevent a database owner or infrastructure administrator from rewriting data and recomputing the chain. Five-minute scheduling means detection is periodic, not instantaneous. Independent log retention, restricted database roles, off-site immutable backups and externally anchored checkpoints remain necessary.

The Celery task, Beat scheduler and external alert delivery must be verified in the target deployment. A configured schedule alone does not prove that Beat is running or that the monitoring sink is receiving events.
