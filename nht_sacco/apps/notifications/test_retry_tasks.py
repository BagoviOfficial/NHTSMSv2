from unittest.mock import patch

from django.test import TestCase

from nht_sacco.apps.notifications.models import (
    Notification,
    NotificationChannel,
    NotificationLog,
    NotificationStatus,
)
from nht_sacco.apps.notifications.services import NotificationDispatcherService
from nht_sacco.apps.notifications.tasks import task_retry_failed_notifications


class RaisingAdapter:
    def send(self, *args, **kwargs):
        raise RuntimeError("provider response included sensitive diagnostic data")


class SuccessfulAdapter:
    def send(self, *args, **kwargs):
        return {
            "success": True,
            "status": NotificationStatus.SENT,
            "external_id": "provider-message-123",
            "error_message": "",
            "raw_response": "accepted",
        }


class NotificationRetryTaskTests(TestCase):
    def setUp(self):
        self.notification = Notification.objects.create(
            channel=NotificationChannel.SMS,
            category="COMPLIANCE",
            title="Compliance reminder",
            message="A document requires attention.",
            recipient_phone="+254700000000",
            status=NotificationStatus.FAILED,
            delivery_attempts=1,
            error_message="Initial provider failure",
        )

    def test_adapter_exception_consumes_attempt_and_records_safe_failure(self):
        with patch.dict(
            NotificationDispatcherService.ADAPTER_MAP,
            {NotificationChannel.SMS: RaisingAdapter},
        ):
            result = task_retry_failed_notifications()

        self.notification.refresh_from_db()
        self.assertEqual(result["retried_count"], 1)
        self.assertEqual(self.notification.delivery_attempts, 2)
        self.assertEqual(self.notification.status, NotificationStatus.FAILED)
        self.assertEqual(
            self.notification.error_message,
            "Notification delivery failed during a retry attempt.",
        )
        self.assertNotIn("sensitive diagnostic data", self.notification.error_message)
        log = NotificationLog.objects.get(notification=self.notification)
        self.assertEqual(log.attempt_number, 2)
        self.assertEqual(log.status, NotificationStatus.FAILED)
        self.assertEqual(log.provider_response, "")

    def test_raised_adapter_errors_stop_after_three_total_attempts(self):
        with patch.dict(
            NotificationDispatcherService.ADAPTER_MAP,
            {NotificationChannel.SMS: RaisingAdapter},
        ):
            first = task_retry_failed_notifications()
            second = task_retry_failed_notifications()
            third = task_retry_failed_notifications()

        self.notification.refresh_from_db()
        self.assertEqual(first["retried_count"], 1)
        self.assertEqual(second["retried_count"], 1)
        self.assertEqual(third["retried_count"], 0)
        self.assertEqual(self.notification.delivery_attempts, 3)
        self.assertEqual(
            NotificationLog.objects.filter(notification=self.notification).count(),
            2,
        )

    def test_missing_adapter_is_recorded_and_bounded(self):
        with patch.object(NotificationDispatcherService, "ADAPTER_MAP", {}):
            result = task_retry_failed_notifications()

        self.notification.refresh_from_db()
        self.assertEqual(result["retried_count"], 1)
        self.assertEqual(self.notification.delivery_attempts, 2)
        self.assertEqual(self.notification.status, NotificationStatus.FAILED)
        self.assertIn("No notification adapter", self.notification.error_message)

    def test_successful_retry_records_provider_outcome(self):
        with patch.dict(
            NotificationDispatcherService.ADAPTER_MAP,
            {NotificationChannel.SMS: SuccessfulAdapter},
        ):
            result = task_retry_failed_notifications()

        self.notification.refresh_from_db()
        self.assertEqual(result["success_count"], 1)
        self.assertEqual(self.notification.delivery_attempts, 2)
        self.assertEqual(self.notification.status, NotificationStatus.SENT)
        self.assertEqual(self.notification.external_id, "provider-message-123")
        self.assertEqual(
            NotificationLog.objects.get(notification=self.notification).attempt_number,
            2,
        )
