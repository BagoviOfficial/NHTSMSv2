"""Scheduled security alert evaluation."""
import logging

from .security_alerts import evaluate_security_alerts

logger = logging.getLogger(__name__)


def task_evaluate_security_alerts():
    try:
        result = evaluate_security_alerts()
        logger.info('Security alert evaluation completed: %s', result)
        return result
    except Exception:
        logger.exception('Security alert evaluation failed.')
        raise


try:
    from celery import shared_task
    task_evaluate_security_alerts = shared_task(
        name='nht_sacco.apps.audit.tasks.task_evaluate_security_alerts'
    )(task_evaluate_security_alerts)
except ImportError:
    pass
