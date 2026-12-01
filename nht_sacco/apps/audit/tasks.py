"""Scheduled security alert evaluation and audit integrity monitoring."""
import logging

from .security_alerts import evaluate_security_alerts
from .integrity import AuditChainIntegrityError, verify_audit_chain

logger = logging.getLogger(__name__)


def task_evaluate_security_alerts():
    try:
        result = evaluate_security_alerts()
        logger.info('Security alert evaluation completed: %s', result)
        return result
    except Exception:
        logger.exception('Security alert evaluation failed.')
        raise


def task_verify_audit_chain_integrity():
    """Verify the chain without writing to it; failures go to operational logs."""
    try:
        result = verify_audit_chain()
    except AuditChainIntegrityError as exc:
        # Do not append an alert to the very audit chain that has failed verification.
        # Route this CRITICAL record to the deployment's central log/monitoring sink.
        logger.critical('AUDIT_CHAIN_INTEGRITY_FAILURE: %s', exc)
        return {'ok': False, 'error': str(exc)}
    except Exception:
        logger.exception('AUDIT_CHAIN_INTEGRITY_CHECK_FAILED: verifier could not complete.')
        return {'ok': False, 'error': 'Integrity verifier could not complete.'}

    logger.info(
        'AUDIT_CHAIN_INTEGRITY_OK: checked %s event(s).',
        result['events_checked'],
    )
    return result


try:
    from celery import shared_task
    task_evaluate_security_alerts = shared_task(
        name='nht_sacco.apps.audit.tasks.task_evaluate_security_alerts'
    )(task_evaluate_security_alerts)
    task_verify_audit_chain_integrity = shared_task(
        name='nht_sacco.apps.audit.tasks.task_verify_audit_chain_integrity'
    )(task_verify_audit_chain_integrity)
except ImportError:
    pass


def task_escalate_security_incident_cases():
    """Evaluate incident SLAs and queue deduplicated in-app escalation notices."""
    from .incident_escalation import evaluate_security_incident_escalations

    try:
        result = evaluate_security_incident_escalations()
        logger.info('Security incident SLA evaluation completed: %s', result)
        return result
    except Exception:
        logger.exception('Security incident SLA evaluation failed.')
        raise


try:
    from celery import shared_task
    task_escalate_security_incident_cases = shared_task(
        name='nht_sacco.apps.audit.tasks.task_escalate_security_incident_cases'
    )(task_escalate_security_incident_cases)
except ImportError:
    pass
