from unittest.mock import Mock, patch
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from apps.accounts.test_member_management import MemberManagementSetup
from .models import AIQuota, AIUsageDay, AIRequestLog, Ticket, GmailMailbox, TicketMessage
from .ai_summary import summarize, SummaryUnavailable
from .ai_usage import AIQuotaExceeded


@override_settings(AI_SUMMARY_PROVIDER="gemini",GEMINI_API_KEY="test-only",GEMINI_SUMMARY_MODEL="test-model")
class AIUsageTests(MemberManagementSetup, TestCase):
    def setUp(self):
        super().setUp()
        mailbox=GmailMailbox.objects.create(organization=self.organization,email="ai@example.com",connected_by=self.admin,history_id="1",connected_at=timezone.now())
        self.ticket=Ticket.objects.create(organization=self.organization,mailbox=mailbox,gmail_thread_id="ai",subject="Export",customer_email="customer@example.com",last_message_at=timezone.now())
        TicketMessage.objects.create(ticket=self.ticket,sender_email="customer@example.com",body="Export fails",occurred_at=timezone.now())

    def response(self):
        response=Mock()
        response.json.return_value={"candidates":[{"finishReason":"STOP","content":{"parts":[{"text":"Please share the error."}]}}],"usageMetadata":{"promptTokenCount":50,"candidatesTokenCount":12}}
        return response

    def test_quota_is_enforced_before_provider_and_usage_is_recorded(self):
        AIQuota.objects.create(organization=self.organization,daily_limit=1)
        with patch("apps.tickets.ai_summary.requests.post",return_value=self.response()) as remote:
            summarize(self.ticket,actor=self.admin)
            with self.assertRaises(AIQuotaExceeded):summarize(self.ticket,actor=self.admin)
        self.assertEqual(remote.call_count,1)
        log=AIRequestLog.objects.get()
        self.assertEqual((log.status,log.input_tokens,log.output_tokens),("success",50,12))
        self.assertEqual(log.requested_by,self.admin)
        self.assertEqual(AIUsageDay.objects.get().requests,1)

    def test_cached_reply_does_not_consume_quota_twice(self):
        with patch("apps.tickets.ai_summary.requests.post",return_value=self.response()) as remote:
            url=reverse("tickets:support-draft",args=[self.ticket.pk])
            self.assertEqual(self.client.post(url,{},format="json").status_code,200)
            self.assertEqual(self.client.post(url,{},format="json").status_code,200)
        self.assertEqual(remote.call_count,1)
        self.assertEqual(AIUsageDay.objects.get().requests,1)

    def test_failure_is_recorded_without_secrets_and_manual_paths_stay_available(self):
        import requests
        with patch("apps.tickets.ai_summary.requests.post",side_effect=requests.Timeout("sensitive provider payload")):
            with self.assertRaises(SummaryUnavailable):summarize(self.ticket)
        log=AIRequestLog.objects.get()
        self.assertEqual(log.status,"failed")
        self.assertEqual(log.error_code,"provider_error")
        self.assertNotIn("sensitive",str(log.__dict__))
        self.assertEqual(self.client.get(reverse("tickets:detail",args=[self.ticket.pk])).status_code,200)
