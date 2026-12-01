"""
Celery background tasks for multi-channel notification processing and retry queues.
"""

import logging
import uuid
from datetime import timedelta

from django.db.models import Q

from django.db import transaction
from django.utils import timezone

from .models import Notification, NotificationStatus, NotificationLog
from .services import NotificationDispatcherService

logger = logging.getLogger(__name__)

MAX_NOTIFICATION_ATTEMPTS = 3
RETRY_BATCH_SIZE = 50
RETRY_CLAIM_LEASE = timedelta(minutes=15)
GENERIC_RETRY_ERROR = "Notification delivery failed during a retry attempt."


def _record_retry_failure(notification, error_message=GENERIC_RETRY_ERROR):
    """Persist a bounded failed attempt without storing exception/provider secrets."""
    notification.delivery_attempts += 1
    notification.status = NotificationStatus.FAILED
    notification.error_message = error_message
    notification.retry_claim_token = None
    notification.retry_claimed_at = None
    notification.save(update_fields=["delivery_attempts", "status", "error_message", "retry_claim_token", "retry_claimed_at"])
    NotificationLog.objects.create(
        notification=notification,
        attempt_number=notification.delivery_attempts,
        status=NotificationStatus.FAILED,
        provider_response="",
    )


def task_retry_failed_notifications():
    """
    Retry failed notifications, persisting every attempt including adapter exceptions.

    The attempt ceiling applies to returned failures and raised exceptions alike.
    Exception text and provider payloads are deliberately excluded from this
    failure path because they may contain recipient data or credentials.
    """
    # Claim a bounded batch in one short transaction. PostgreSQL's
    # SKIP LOCKED lets overlapping workers claim disjoint rows.
    claim_token = uuid.uuid4()
    claim_cutoff = timezone.now() - RETRY_CLAIM_LEASE
    with transaction.atomic():
        failed_notifs = list(
            Notification.objects.select_for_update(skip_locked=True)
            .filter(
                status=NotificationStatus.FAILED,
                delivery_attempts__lt=MAX_NOTIFICATION_ATTEMPTS,
            )
            .filter(
                Q(retry_claimed_at__isnull=True)
                | Q(retry_claimed_at__lt=claim_cutoff)
            )
            .order_by("created_at")[:RETRY_BATCH_SIZE]
        )
        claimed_at = timezone.now()
        for notification in failed_notifs:
            notification.retry_claim_token = claim_token
            notification.retry_claimed_at = claimed_at
            notification.save(update_fields=["retry_claim_token", "retry_claimed_at"])

    retried_count = 0
    success_count = 0

    for notif in failed_notifs:
        adapter_class = NotificationDispatcherService.ADAPTER_MAP.get(notif.channel)
        if not adapter_class:
            _record_retry_failure(
                notif,
                error_message=f"No notification adapter is configured for channel {notif.channel}.",
            )
            retried_count += 1
            continue

        recipient_target = (
            notif.recipient_phone
            or notif.recipient_email
            or (notif.recipient_user.username if notif.recipient_user else "")
        )

        # Include adapter construction and invocation in the guarded operation.
        # A raised exception must consume an attempt or the scheduled task can
        # retry the same record forever without ever reaching its retry ceiling.
        try:
            adapter = adapter_class()
            result = adapter.send(recipient_target, notif.title, notif.message, {})
            if not isinstance(result, dict):
                raise TypeError("Notification adapter returned an invalid result.")
        except Exception:
            logger.error(
                "Notification retry adapter raised an exception; notification_id=%s channel=%s",
                notif.pk,
                notif.channel,
            )
            _record_retry_failure(notif)
            retried_count += 1
            continue

        notif.delivery_attempts += 1
        notif.retry_claim_token = None
        notif.retry_claimed_at = None
        notif.status = result.get("status", NotificationStatus.FAILED)
        notif.external_id = result.get("external_id", notif.external_id)
        notif.error_message = result.get("error_message", "")
        was_successful = bool(result.get("success"))
        if was_successful:
            notif.sent_at = timezone.now()

        # Persist the provider outcome and attempt log together. If persistence
        # fails after provider acceptance, do not overwrite a potentially
        # successful outcome with a fabricated adapter failure.
        try:
            with transaction.atomic():
                notif.save(
                    update_fields=[
                        "delivery_attempts",
                        "status",
                        "external_id",
                        "error_message",
                        "sent_at",
                        "retry_claim_token",
                        "retry_claimed_at",
                    ]
                )
                NotificationLog.objects.create(
                    notification=notif,
                    attempt_number=notif.delivery_attempts,
                    status=notif.status,
                    provider_response=result.get("raw_response", ""),
                )
            retried_count += 1
            if was_successful:
                success_count += 1
        except Exception:
            logger.error(
                "Could not persist notification retry outcome; notification_id=%s channel=%s",
                notif.pk,
                notif.channel,
            )

    logger.info(
        "Notification retry task completed. Retried: %s, Succeeded: %s",
        retried_count,
        success_count,
    )
    return {"retried_count": retried_count, "success_count": success_count}


try:
    from celery import shared_task

    task_retry_failed_notifications = shared_task(
        name="nht_sacco.apps.notifications.tasks.task_retry_failed_notifications"
    )(task_retry_failed_notifications)
except ImportError:
    pass
