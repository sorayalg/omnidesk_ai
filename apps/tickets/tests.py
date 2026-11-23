import base64
import logging
import time
import uuid
from datetime import timedelta
from unittest.mock import patch

from cryptography.fernet import Fernet
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APIClient

from apps.accounts.test_member_management import MemberManagementSetup
from apps.organizations.models import Organization
from .logging import RedactOAuthQuery
from .models import GmailMailbox, Ticket, TicketMessage
from .services import ingest, reply, sync_mailbox


class TicketTests(MemberManagementSetup, TestCase):
    def setUp(self):
        super().setUp()
        self.agent = self.member("agent@example.com")
        self.mailbox = GmailMailbox.objects.create(organization=self.organization, email="support@example.com",
            connected_by=self.admin, encrypted_credentials="encrypted", history_id="10",
            connected_at=timezone.now() - timedelta(hours=1), last_reconciled_at=timezone.now())
        self.other = Organization.objects.create(name="Other", is_active=True)

    def test_non_support_move_filter_restore_and_company_analytics(self):
        ticket = self.ticket()
        self.client.force_login(self.agent)
        url = reverse("tickets:detail", args=[ticket.pk])
        self.assertEqual(self.client.patch(url, {"status": "non_support"}, content_type="application/json").status_code, 204)
        self.assertEqual(self.client.get(reverse("tickets:list"), {"status": "all"}).data["count"], 0)
        result = self.client.get(reverse("tickets:list"), {"status": "non_support"}).data
        self.assertEqual(result["count"], 1)
        self.assertEqual(result["results"][0]["id"], ticket.pk)
        self.assertEqual(result["results"][0]["non_support_by"]["id"], self.agent.pk)
        self.assertIsNotNone(result["results"][0]["non_support_at"])
        original_time = result["results"][0]["non_support_at"]
        self.client.patch(url, {"status": "non_support"}, content_type="application/json")
        self.assertEqual(self.client.get(url).data["non_support_at"], original_time)
        ingest(self.mailbox, self.raw("m2"))
        ticket.refresh_from_db()
        self.assertEqual(ticket.status, "non_support")
        self.assertEqual(ticket.non_support_by_id, self.agent.pk)
        self.client.force_login(self.admin)
        summary = self.client.get(reverse("tickets:company-analytics")).data["summary"]
        self.assertEqual(summary["non_support"], 1)
        self.assertEqual(summary["unassigned_open"], 0)
        self.assertEqual(summary["total"], 1)
        self.assertEqual(self.client.patch(url, {"status": "pending"}, content_type="application/json").status_code, 204)
        self.assertEqual(self.client.get(reverse("tickets:list"), {"status": "all"}).data["count"], 1)

        ticket.refresh_from_db()
        self.assertIsNone(ticket.non_support_by_id)
        self.assertIsNone(ticket.non_support_at)

    def test_non_support_transition_is_organization_scoped(self):
        ticket = self.ticket()
        ticket.organization = self.other
        ticket.save()
        self.client.force_login(self.agent)
        self.assertEqual(self.client.patch(reverse("tickets:detail", args=[ticket.pk]),
            {"status": "non_support"}, content_type="application/json").status_code, 404)
        ticket.refresh_from_db()
        self.assertEqual(ticket.status, "pending")

    def test_manual_refresh_syncs_active_mailboxes_in_current_org_only(self):
        foreign = GmailMailbox.objects.create(organization=self.other, email="foreign-sync@example.com", connected_by=self.admin,
            connected_at=timezone.now(), history_id="1")
        self.client.force_login(self.agent)
        with patch("apps.tickets.sync_health.run_sync", return_value="ok") as sync:
            response = self.client.post(reverse("tickets:refresh"), {}, format="json")
        self.assertEqual(response.status_code, 200)
        sync.assert_called_once_with(self.mailbox.pk, force=True)
        self.assertFalse(response.data["has_errors"])
        self.assertEqual(response.data["results"][0]["id"], self.mailbox.pk)
        self.mailbox.is_active = False
        self.mailbox.save()
        with patch("apps.tickets.sync_health.run_sync") as sync:
            response = self.client.post(reverse("tickets:refresh"), {}, format="json")
        sync.assert_not_called()
        self.assertEqual(response.data["results"], [])

    def raw(self, id="m1", sender="Customer <customer@example.com>", thread="thread1", **changes):
        return {"id": id, "threadId": thread, "internalDate": str(int(timezone.now().timestamp() * 1000)),
            "labelIds": ["SENT"] if sender == self.mailbox.email else ["INBOX"], "payload": {"mimeType": "text/plain",
                "headers": [{"name": "From", "value": sender}, {"name": "Subject", "value": "Help needed"},
                            {"name": "Message-ID", "value": f"<{id}@example.com>"}],
                "body": {"data": base64.urlsafe_b64encode(b"Please help").decode()}}, **changes}

    def ticket(self):
        ingest(self.mailbox, self.raw())
        return Ticket.objects.get()

    def test_incoming_message_dedup_and_threading(self):
        ingest(self.mailbox, self.raw())
        ingest(self.mailbox, self.raw())
        ingest(self.mailbox, self.raw("m2"))
        self.assertEqual(Ticket.objects.count(), 1)
        self.assertEqual(TicketMessage.objects.count(), 2)
        self.assertEqual(Ticket.objects.get().status, "pending")

    def test_all_org_roles_share_tickets_but_not_other_organizations(self):
        ticket = self.ticket()
        foreign = Ticket.objects.create(organization=self.other, mailbox=self.mailbox,
            gmail_thread_id="foreign", customer_email="other@example.com", subject="Secret", last_message_at=timezone.now())
        for role in ("agent", "manager", "admin"):
            self.agent.role = role
            self.agent.save()
            self.client.force_login(self.agent)
            response = self.client.get(reverse("tickets:list"))
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.data["count"], 1)
            self.assertEqual(self.client.get(reverse("tickets:detail", args=[foreign.pk])).status_code, 404)
            self.assertEqual(self.client.get(reverse("tickets:detail", args=[ticket.pk])).status_code, 200)

    def test_connect_and_disconnect_are_admin_only(self):
        self.client.force_login(self.agent)
        self.assertEqual(self.client.post(reverse("tickets:connect"), {}, format="json").status_code, 403)
        self.assertEqual(self.client.post(reverse("tickets:disconnect", args=[self.mailbox.pk]), {}, format="json").status_code, 403)

    def test_secret_fields_never_serialized(self):
        response = self.client.get(reverse("tickets:mailboxes"))
        self.assertNotIn("encrypted", response.content.decode())
        self.assertNotIn("history_id", response.content.decode())
        self.assertEqual(response["Cache-Control"], "no-store")

    def test_csrf_required_for_mutations(self):
        client = APIClient(enforce_csrf_checks=True)
        client.force_login(self.admin)
        self.assertEqual(client.post(reverse("tickets:connect"), {}, format="json").status_code, 403)

    def test_inactive_organization_and_expired_subscription_denied(self):
        self.subscription.ends_at = timezone.now() - timedelta(seconds=1)
        self.subscription.save()
        self.assertEqual(self.client.get(reverse("tickets:list")).status_code, 403)

    def test_actual_reply_marks_first_replied_and_duplicate_request_sends_once(self):
        ticket = self.ticket()
        request_id = uuid.uuid4()
        with patch("apps.tickets.services.Gmail") as gateway:
            gateway.return_value.send.return_value = {"id": "sent1"}
            first = reply(ticket, self.agent, "Our answer", request_id)
            second = reply(ticket, self.agent, "Our answer", request_id)
            self.assertEqual(first.pk, second.pk)
            gateway.return_value.send.assert_called_once()
            raw = gateway.return_value.send.call_args.args[1]
            self.assertIn(b"To: customer@example.com", raw)
            self.assertIn(b"In-Reply-To: <m1@example.com>", raw)
        ticket.refresh_from_db()
        self.assertEqual(ticket.status, "first_replied")
        self.assertIsNotNone(ticket.first_replied_at)

    def test_send_timeout_is_uncertain_and_not_retried(self):
        ticket = self.ticket()
        request_id = uuid.uuid4()
        with patch("apps.tickets.services.Gmail") as gateway:
            gateway.return_value.send.side_effect = TimeoutError()
            message = reply(ticket, self.agent, "Answer", request_id)
            self.assertEqual(message.delivery, "uncertain")
            reply(ticket, self.agent, "Answer", request_id)
            gateway.return_value.send.assert_called_once()
        ticket.refresh_from_db()
        self.assertEqual(ticket.status, "pending")
        sent = self.raw("sent1", sender=self.mailbox.email)
        sent["payload"]["headers"][-1]["value"] = message.message_id
        ingest(self.mailbox, sent)
        message.refresh_from_db()
        self.assertEqual(message.delivery, "sent")
        self.assertEqual(ticket.messages.count(), 2)

    def test_new_customer_reply_reopens_resolved_ticket(self):
        ticket = self.ticket()
        ticket.status = "resolved"
        ticket.resolved_at = timezone.now() - timedelta(seconds=1)
        ticket.save()
        ingest(self.mailbox, self.raw("m2"))
        ticket.refresh_from_db()
        self.assertEqual(ticket.status, "pending")
        self.assertIsNone(ticket.resolved_at)

    def test_external_sent_message_marks_first_reply_but_unsolicited_sent_is_ignored(self):
        self.ticket()
        ingest(self.mailbox, self.raw("sent1", sender=self.mailbox.email))
        ingest(self.mailbox, self.raw("sent2", sender=self.mailbox.email, thread="unsolicited"))
        self.assertEqual(Ticket.objects.count(), 1)
        self.assertEqual(Ticket.objects.get().status, "first_replied")

    def test_forged_sender_does_not_claim_an_agent_reply(self):
        self.ticket()
        ingest(self.mailbox, self.raw("spoof", sender=self.mailbox.email, labelIds=["INBOX"]))
        self.assertEqual(Ticket.objects.get().status, "pending")
        self.assertFalse(TicketMessage.objects.get(gmail_message_id="spoof").is_outbound)

    def test_spam_drafts_and_preconnection_mail_not_imported(self):
        for label in ("SPAM", "TRASH", "DRAFT"):
            ingest(self.mailbox, self.raw(labelIds=[label]))
        ingest(self.mailbox, self.raw(internalDate="1000"))
        self.assertFalse(Ticket.objects.exists())

    def test_html_is_plaintext_without_scripts(self):
        raw = self.raw()
        raw["payload"]["mimeType"] = "text/html"
        raw["payload"]["body"]["data"] = base64.urlsafe_b64encode(b'<p>Hello</p><script>bad()</script><img src="https://tracker/">').decode()
        ingest(self.mailbox, raw)
        self.assertEqual(TicketMessage.objects.get().body.strip(), "Hello")

    def test_status_cannot_claim_first_reply_without_sending(self):
        ticket = self.ticket()
        url = reverse("tickets:detail", args=[ticket.pk])
        self.assertEqual(self.client.patch(url, {"status": "first_replied"}, format="json").status_code, 400)
        self.assertEqual(self.client.patch(url, {"status": "resolved"}, format="json").status_code, 204)

    def test_wrong_oauth_state_and_expired_flow_rejected_before_token_exchange(self):
        for state, created in (("wrong", time.time()), ("expected", time.time() - 601)):
            session = self.client.session
            session["gmail_oauth"] = {"state": "expected", "verifier": "secret", "created": created,
                "user": self.admin.pk, "organization": self.organization.pk}
            session.save()
            with patch("apps.tickets.gmail.flow") as oauth:
                response = self.client.get(reverse("tickets:callback"), {"state": state, "code": "secret-code"})
                self.assertIn("gmail=failed", response.url)
                oauth.assert_not_called()

    @override_settings(GMAIL_TOKEN_ENCRYPTION_KEY=Fernet.generate_key().decode())
    def test_successful_oauth_connection_encrypts_credentials(self):
        session = self.client.session
        session["gmail_oauth"] = {"state": "expected", "verifier": "verifier", "created": time.time(),
            "user": self.admin.pk, "organization": self.organization.pk}
        session.save()
        with patch("apps.tickets.gmail.flow") as oauth, patch("apps.tickets.gmail.Gmail") as gateway:
            oauth.return_value.credentials.refresh_token = "refresh-secret"
            from .gmail import SCOPES
            oauth.return_value.credentials.granted_scopes = SCOPES
            oauth.return_value.credentials.to_json.return_value = '{"refresh_token":"refresh-secret"}'
            gateway.return_value.profile.return_value = {"emailAddress": "second@example.com", "historyId": "99"}
            response = self.client.get(reverse("tickets:callback"), {"state": "expected", "code": "code"})
            self.assertIn("gmail=connected", response.url)
            mailbox = GmailMailbox.objects.get(email="second@example.com")
            self.assertNotIn("refresh-secret", mailbox.encrypted_credentials)
            self.assertEqual(mailbox.history_id, "99")

    def test_history_cursor_only_advances_after_successful_import(self):
        with patch("apps.tickets.services.Gmail") as gateway, patch("apps.tickets.services.encrypt", return_value="new-encrypted"):
            gateway.return_value.call.side_effect = [
                {"historyId": "11", "history": [{"messagesAdded": [{"message": {"id": "m1"}}]}]}, self.raw()]
            sync_mailbox(self.mailbox.pk)
            self.mailbox.refresh_from_db()
            self.assertEqual(self.mailbox.history_id, "11")
            self.assertEqual(Ticket.objects.count(), 1)
            gateway.return_value.call.side_effect = RuntimeError()
            with self.assertRaises(RuntimeError):
                sync_mailbox(self.mailbox.pk)
            self.mailbox.refresh_from_db()
            self.assertEqual(self.mailbox.history_id, "11")

    def test_oauth_query_is_redacted_from_development_logs(self):
        record = logging.LogRecord("django.server", logging.INFO, "", 0,
            '"GET %s HTTP/1.1"', ("/api/tickets/gmail/callback/?code=secret&state=secret",), None)
        RedactOAuthQuery().filter(record)
        self.assertNotIn("secret", record.getMessage())

    def test_disconnect_erases_credentials_but_keeps_history(self):
        ticket = self.ticket()
        response = self.client.post(reverse("tickets:disconnect", args=[self.mailbox.pk]), {}, format="json")
        self.assertEqual(response.status_code, 204)
        self.mailbox.refresh_from_db()
        self.assertFalse(self.mailbox.is_active)
        self.assertEqual(self.mailbox.encrypted_credentials, "")
        self.assertTrue(Ticket.objects.filter(pk=ticket.pk).exists())
        with patch("apps.tickets.services.Gmail") as gateway:
            response = self.client.post(reverse("tickets:reply", args=[ticket.pk]),
                {"body": "Answer", "request_id": str(uuid.uuid4())}, format="json")
            self.assertEqual(response.status_code, 400)
            gateway.assert_not_called()

    def test_foreign_ticket_mutations_are_not_found(self):
        ticket = self.ticket()
        ticket.organization = self.other
        ticket.save()
        self.assertEqual(self.client.patch(reverse("tickets:detail", args=[ticket.pk]),
            {"status": "resolved"}, format="json").status_code, 404)
        self.assertEqual(self.client.post(reverse("tickets:reply", args=[ticket.pk]),
            {"body": "Answer", "request_id": str(uuid.uuid4())}, format="json").status_code, 404)

    def test_history_404_rescans_and_paginated_history_is_deduplicated(self):
        from requests import HTTPError, Response as HTTPResponse
        response = HTTPResponse()
        response.status_code = 404
        expired = HTTPError(response=response)
        with patch("apps.tickets.services.Gmail") as gateway, patch("apps.tickets.services.encrypt", return_value="encrypted"):
            gateway.return_value.profile.return_value = {"historyId": "20"}
            gateway.return_value.call.side_effect = [expired,
                {"messages": [{"id": "m1"}], "nextPageToken": "next"},
                {"messages": [{"id": "m1"}]}, self.raw()]
            sync_mailbox(self.mailbox.pk)
            self.mailbox.refresh_from_db()
            self.assertEqual(self.mailbox.history_id, "20")
            self.assertEqual(TicketMessage.objects.count(), 1)

    def test_inactive_member_cannot_reserve_an_outgoing_reply(self):
        from django.core.exceptions import PermissionDenied
        ticket = self.ticket()
        type(self.agent).objects.filter(pk=self.agent.pk).update(is_active=False)
        with patch("apps.tickets.services.Gmail") as gateway, self.assertRaises(PermissionDenied):
            reply(ticket, self.agent, "Answer", uuid.uuid4())
        gateway.assert_not_called()
        self.assertEqual(ticket.messages.count(), 1)

    def test_deleted_message_does_not_block_history_progress(self):
        from requests import HTTPError, Response as HTTPResponse
        response = HTTPResponse()
        response.status_code = 404
        with patch("apps.tickets.services.Gmail") as gateway, patch("apps.tickets.services.encrypt", return_value="encrypted"):
            gateway.return_value.call.side_effect = [
                {"historyId": "30", "history": [{"messagesAdded": [{"message": {"id": "deleted"}}]}]},
                HTTPError(response=response)]
            sync_mailbox(self.mailbox.pk)
        self.mailbox.refresh_from_db()
        self.assertEqual(self.mailbox.history_id, "30")
