import base64
from datetime import timedelta
from unittest.mock import patch

from django.test import TestCase
from django.utils import timezone
from google.auth.exceptions import RefreshError
from requests import HTTPError, Response

from .models import GmailImportIssue, GmailMailbox, TicketMessage
from .services import sync_mailbox
from .sync_health import error_code, mailbox_health, run_sync
from .test_assignment import AssignmentSetup


class SyncRecoveryTests(AssignmentSetup, TestCase):
    def raw(self, remote_id, sender="customer@example.com"):
        return {"id": remote_id, "threadId": "new-thread", "labelIds": ["INBOX"],
            "internalDate": str(int((timezone.now() + timedelta(seconds=1)).timestamp() * 1000)),
            "payload": {"mimeType": "text/plain", "headers": [
                {"name": "From", "value": sender}, {"name": "Subject", "value": "Question"}],
                "body": {"data": base64.urlsafe_b64encode(b"Help").decode()}}}

    def test_transient_failure_keeps_connection_and_checkpoint_and_schedules_backoff(self):
        with patch("apps.tickets.services.sync_mailbox", side_effect=TimeoutError()):
            self.assertEqual(run_sync(self.mailbox.pk), "network_error")
            self.mailbox.refresh_from_db()
            self.assertTrue(self.mailbox.is_active)
            self.assertEqual(self.mailbox.history_id, "1")
            self.assertEqual(self.mailbox.consecutive_failures, 1)
            self.assertEqual(mailbox_health(self.mailbox), "retrying")
            self.assertIsNone(run_sync(self.mailbox.pk))
            self.assertEqual(run_sync(self.mailbox.pk, force=True), "network_error")
        self.mailbox.refresh_from_db()
        self.assertEqual(self.mailbox.consecutive_failures, 2)
        self.assertGreater(self.mailbox.next_retry_at, timezone.now() + timedelta(seconds=50))

    def test_successful_retry_clears_failure_and_reconciles_without_history_event(self):
        GmailMailbox.objects.filter(pk=self.mailbox.pk).update(sync_error="network_error", consecutive_failures=2)
        with patch("apps.tickets.services.Gmail") as gateway, patch("apps.tickets.services.encrypt", return_value="encrypted"):
            gateway.return_value.call.side_effect = [
                {"historyId": "3"}, {"messages": [{"id": "missed"}]}, self.raw("missed")]
            self.assertEqual(run_sync(self.mailbox.pk, force=True), "ok")
        self.mailbox.refresh_from_db()
        self.assertEqual(self.mailbox.history_id, "3")
        self.assertEqual(self.mailbox.consecutive_failures, 0)
        self.assertEqual(self.mailbox.sync_error, "")
        self.assertIsNone(self.mailbox.next_retry_at)
        self.assertIsNotNone(self.mailbox.last_reconciled_at)
        self.assertTrue(TicketMessage.objects.filter(gmail_message_id="missed").exists())

    def test_expired_authorization_is_distinct_from_a_network_failure(self):
        with patch("apps.tickets.services.sync_mailbox", side_effect=RefreshError("secret not for logs", {"error": "invalid_grant"})):
            self.assertEqual(run_sync(self.mailbox.pk), "auth_required")
        self.mailbox.refresh_from_db()
        self.assertEqual(mailbox_health(self.mailbox), "reconnect_required")
        self.assertTrue(self.mailbox.is_active)
        self.assertNotIn("secret", self.mailbox.sync_error)

    def test_failed_scan_never_advances_cursor(self):
        with patch("apps.tickets.services.Gmail") as gateway:
            gateway.return_value.call.side_effect = [{"historyId": "99"}, TimeoutError()]
            self.assertEqual(run_sync(self.mailbox.pk), "network_error")
        self.mailbox.refresh_from_db()
        self.assertEqual(self.mailbox.history_id, "1")
        self.assertIsNone(self.mailbox.last_reconciled_at)

    def test_unparsed_message_is_durable_and_does_not_block_good_mail(self):
        GmailMailbox.objects.filter(pk=self.mailbox.pk).update(last_reconciled_at=timezone.now())
        def call(path, **kwargs):
            if path == "history":
                return {"historyId": "4", "history": [{"messagesAdded": [
                    {"message": {"id": "good"}}, {"message": {"id": "bad"}}]}]}
            return self.raw(path.split("/")[-1], "broken" if path.endswith("bad") else "customer@example.com")
        with patch("apps.tickets.services.Gmail") as gateway, patch("apps.tickets.services.encrypt", return_value="encrypted"):
            gateway.return_value.call.side_effect = call
            sync_mailbox(self.mailbox.pk)
        self.assertTrue(TicketMessage.objects.filter(gmail_message_id="good").exists())
        self.assertEqual(GmailImportIssue.objects.get().gmail_message_id, "bad")
        self.mailbox.refresh_from_db()
        self.assertEqual(self.mailbox.history_id, "4")
        GmailImportIssue.objects.update(next_retry_at=timezone.now() - timedelta(seconds=1))
        with patch("apps.tickets.services.Gmail") as gateway, patch("apps.tickets.services.encrypt", return_value="encrypted"):
            gateway.return_value.call.side_effect = [{"historyId": "5"}, self.raw("bad")]
            sync_mailbox(self.mailbox.pk)
        self.assertFalse(GmailImportIssue.objects.exists())
        self.assertTrue(TicketMessage.objects.filter(gmail_message_id="bad").exists())

    def test_stale_failure_cannot_overwrite_a_reconnected_mailbox(self):
        def reconnected_then_old_failure(pk):
            GmailMailbox.objects.filter(pk=pk).update(connection_version=2, sync_error="", encrypted_credentials="new")
            raise TimeoutError()
        with patch("apps.tickets.services.sync_mailbox", side_effect=reconnected_then_old_failure):
            self.assertIsNone(run_sync(self.mailbox.pk))
        self.mailbox.refresh_from_db()
        self.assertEqual(self.mailbox.sync_error, "")
        self.assertEqual(self.mailbox.consecutive_failures, 0)

    def test_known_messages_are_not_fetched_again_during_reconciliation(self):
        TicketMessage.objects.create(ticket=self.ticket, gmail_message_id="known", sender_email="customer@example.com",
            body="Known", occurred_at=timezone.now())
        with patch("apps.tickets.services.Gmail") as gateway, patch("apps.tickets.services.encrypt", return_value="encrypted"):
            gateway.return_value.call.side_effect = [{"historyId": "2"}, {"messages": [{"id": "known"}]}]
            sync_mailbox(self.mailbox.pk)
            self.assertEqual(gateway.return_value.call.call_count, 2)
        self.assertEqual(TicketMessage.objects.count(), 1)

    def test_stalled_worker_is_visible_without_disconnect(self):
        self.mailbox.last_synced_at = timezone.now() - timedelta(minutes=4)
        self.assertEqual(mailbox_health(self.mailbox), "stale")
        self.mailbox.last_synced_at = timezone.now()
        self.assertEqual(mailbox_health(self.mailbox), "healthy")
        self.mailbox.is_active = False
        self.assertEqual(mailbox_health(self.mailbox), "disconnected")

    def test_rate_limit_and_provider_errors_use_safe_codes(self):
        response = Response()
        response.status_code = 429
        self.assertEqual(error_code(HTTPError(response=response)), "rate_limited")
        response.status_code = 503
        self.assertEqual(error_code(HTTPError(response=response)), "provider_error")
