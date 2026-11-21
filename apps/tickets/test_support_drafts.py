from unittest.mock import patch
from .test_engineering import EngineeringTests
from .models import TicketMessage, SupportDraft
from django.urls import reverse
from django.utils import timezone


class SupportDraftTests(EngineeringTests):
    def test_saved_draft_is_reused_and_never_sent(self):
        message = TicketMessage.objects.create(ticket=self.ticket, sender_email="customer@example.com", body="Export broken", occurred_at=timezone.now())
        url = reverse("tickets:support-draft", args=[self.ticket.pk])
        self.client.force_login(self.agent)
        with patch("apps.tickets.support_drafts.summarize", return_value={"description": "Could you share the error?"}) as generate:
            first = self.client.post(url, {}, format="json")
            second = self.client.post(url, {}, format="json")
        self.assertEqual(first.status_code, 200)
        self.assertEqual(first.data, second.data)
        self.assertEqual(generate.call_count, 1)
        self.assertEqual(SupportDraft.objects.get().source_message_id, message.pk)
        self.assertFalse(self.ticket.messages.filter(is_outbound=True).exists())

    def test_draft_excludes_non_support_and_engineers(self):
        url = reverse("tickets:support-draft", args=[self.ticket.pk])
        self.ticket.status = "non_support"
        self.ticket.save()
        with patch("apps.tickets.support_drafts.summarize") as generate:
            self.assertEqual(self.client.post(url, {}, format="json").data["body"], "")
            generate.assert_not_called()
        self.client.force_login(self.engineer)
        self.assertEqual(self.client.post(url, {}, format="json").status_code, 403)

    def test_new_message_during_generation_discards_stale_reply(self):
        TicketMessage.objects.create(ticket=self.ticket, sender_email="customer@example.com", body="First", occurred_at=timezone.now())
        def generate(*args, **kwargs):
            TicketMessage.objects.create(ticket=self.ticket, sender_email="customer@example.com", body="Update", occurred_at=timezone.now())
            return {"description": "Old draft"}
        with patch("apps.tickets.support_drafts.summarize", side_effect=generate):
            response = self.client.post(reverse("tickets:support-draft", args=[self.ticket.pk]), {}, format="json")
        self.assertEqual(response.data["body"], "")
        self.assertFalse(SupportDraft.objects.exclude(body="").exists())
