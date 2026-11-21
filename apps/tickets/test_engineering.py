from django.test import TestCase
from django.urls import reverse
from django.utils import timezone
from apps.accounts.test_member_management import MemberManagementSetup
from apps.organizations.models import Organization
from .models import GmailMailbox, Ticket, EngineeringTicket, EngineeringNotification


class EngineeringTests(MemberManagementSetup, TestCase):
    def setUp(self):
        super().setUp()
        self.engineer = self.member("engineer@example.com", role="engineer")
        self.agent = self.member("support@example.com")
        mailbox = GmailMailbox.objects.create(organization=self.organization, email="inbox@example.com", connected_by=self.admin,
            connected_at=timezone.now(), history_id="1")
        self.ticket = Ticket.objects.create(organization=self.organization, mailbox=mailbox, gmail_thread_id="thread",
            subject="Broken feature", customer_email="customer@example.com", last_message_at=timezone.now(), assigned_to=self.agent)
        self.list_url = reverse("tickets:engineering-list")

    def refer(self):
        self.client.force_login(self.agent)
        response = self.client.post(self.list_url, {"support_ticket_id": self.ticket.pk, "description": "Steps to reproduce"}, format="json")
        self.assertEqual(response.status_code, 201)
        return response.data["id"]

    def test_referral_claim_resolve_notify_and_keep_support_open(self):
        pk = self.refer()
        duplicate = self.client.post(self.list_url, {"support_ticket_id": self.ticket.pk, "description": "Again"}, format="json")
        self.assertEqual(duplicate.data["id"], pk)
        self.assertEqual(EngineeringTicket.objects.count(), 1)
        detail = reverse("tickets:engineering-detail", args=[pk])
        self.client.force_login(self.engineer)
        self.assertEqual(self.client.get(self.list_url).data["count"], 1)
        self.assertEqual(self.client.patch(detail, {"status": "resolved", "result": "Fixed"}, format="json").status_code, 403)
        self.assertEqual(self.client.patch(detail, {"assigned_to": self.engineer.pk}, format="json").status_code, 200)
        self.assertEqual(self.client.patch(detail, {"status": "resolved"}, format="json").status_code, 400)
        result = self.client.patch(detail, {"status": "resolved", "result": "Fixed in release"}, format="json")
        self.assertEqual(result.status_code, 200)
        self.assertEqual(result.data["resolved_by"]["id"], self.engineer.pk)
        self.assertEqual(self.client.get(self.list_url).data["count"], 0)
        self.ticket.refresh_from_db()
        self.assertEqual(self.ticket.status, "pending")
        self.client.force_login(self.agent)
        context = self.client.get(reverse("tickets:detail", args=[self.ticket.pk])).data
        self.assertEqual(context["engineering_tickets"][0]["result"], "Fixed in release")
        url = reverse("tickets:engineering-notifications")
        notice = self.client.get(url).data
        self.assertEqual(notice["count"], 1)
        self.assertEqual(self.client.patch(url, {"id": notice["results"][0]["id"]}, format="json").status_code, 204)
        self.assertEqual(self.client.get(url).data["count"], 0)
        self.assertEqual(self.client.patch(detail, {"result": "Changed"}, format="json").status_code, 403)

    def test_cross_organization_isolation_and_engineer_customer_permissions(self):
        pk = self.refer()
        other = Organization.objects.create(name="Other", is_active=True)
        self.ticket.organization = other
        self.ticket.save()
        self.client.force_login(self.engineer)
        self.assertEqual(self.client.get(self.list_url).data["count"], 0)
        self.assertEqual(self.client.get(reverse("tickets:engineering-detail", args=[pk])).status_code, 404)
        self.assertEqual(self.client.patch(reverse("tickets:engineering-detail", args=[pk]), {"assigned_to": self.engineer.pk}, format="json").status_code, 404)
        self.ticket.organization = self.organization
        self.ticket.save()
        self.assertEqual(self.client.post(self.list_url, {"support_ticket_id": self.ticket.pk, "description": "New"}, format="json").status_code, 403)
        self.assertEqual(self.client.patch(reverse("tickets:detail", args=[self.ticket.pk]), {"status": "resolved"}, format="json").status_code, 403)
        from .services import reply
        from django.core.exceptions import ValidationError
        from uuid import uuid4
        with self.assertRaises(ValidationError):
            reply(self.ticket, self.engineer, "Customer email", uuid4())

    def test_engineer_can_be_invited_and_page_is_accessible(self):
        self.assertEqual(self.client.post(reverse("invitations:list-create"), {"email": "new-engineer@example.com", "role": "engineer"}, format="json").status_code, 201)
        self.client.force_login(self.engineer)
        self.assertEqual(self.client.get(reverse("engineering-page")).status_code, 200)
        self.assertEqual(self.client.get(reverse("tickets-page")).status_code, 200)

    def test_ai_summary_reads_full_thread_without_creating_referral(self):
        from unittest.mock import patch, Mock
        from django.test import override_settings
        from .models import TicketMessage
        import json
        for index in range(55):
            TicketMessage.objects.create(ticket=self.ticket, gmail_message_id=str(index), sender_email="customer@example.com",
                body=f"Message {index}", occurred_at=timezone.now())
        self.client.force_login(self.agent)
        url = reverse("tickets:engineering-summary", args=[self.ticket.pk])
        response = Mock()
        response.json.return_value = {"status": "completed", "output": [{"type": "message", "content": [{"type": "output_text", "text": "Problem: export fails"}]}]}
        with override_settings(AI_SUMMARY_PROVIDER="openai", OPENAI_API_KEY="test-secret", OPENAI_SUMMARY_MODEL="configured-model"), patch("apps.tickets.ai_summary.requests.post", return_value=response) as post:
            result = self.client.post(url, {}, format="json")
        self.assertEqual(result.status_code, 200)
        self.assertEqual(result.data["message_count"], 55)
        self.assertEqual(result.data["description"], "Problem: export fails")
        sent = post.call_args.kwargs["json"]
        self.assertEqual(len(json.loads(sent["input"])["messages"]), 55)
        self.assertFalse(sent["store"])
        self.assertEqual(sent["model"], "configured-model")
        self.assertEqual(EngineeringTicket.objects.count(), 0)

    def test_ai_summary_configuration_failure_and_access(self):
        from unittest.mock import patch
        from django.test import override_settings
        import requests
        url = reverse("tickets:engineering-summary", args=[self.ticket.pk])
        with override_settings(AI_SUMMARY_PROVIDER="openai", OPENAI_API_KEY=""):
            response = self.client.post(url, {}, format="json")
        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.data["code"], "ai_not_configured")
        self.client.force_login(self.engineer)
        self.assertEqual(self.client.post(url, {}, format="json").status_code, 403)
        self.client.force_login(self.agent)
        self.assertEqual(self.client.post(reverse("tickets:engineering-summary", args=[99999]), {}, format="json").status_code, 404)
        from .models import TicketMessage
        TicketMessage.objects.create(ticket=self.ticket, sender_email="customer@example.com", body="Problem", occurred_at=timezone.now())
        with override_settings(AI_SUMMARY_PROVIDER="openai", OPENAI_API_KEY="secret"), patch("apps.tickets.ai_summary.requests.post", side_effect=requests.Timeout("secret provider content")):
            response = self.client.post(url, {}, format="json")
        self.assertEqual(response.status_code, 503)
        self.assertNotIn("secret", str(response.data))

    def test_gemini_summary_and_blocked_output(self):
        from unittest.mock import Mock, patch
        from django.test import override_settings
        from .models import TicketMessage
        import json
        TicketMessage.objects.create(ticket=self.ticket, sender_email="customer@example.com", body="Export fails", occurred_at=timezone.now())
        url = reverse("tickets:engineering-summary", args=[self.ticket.pk])
        response = Mock()
        response.json.return_value = {"candidates": [{"finishReason": "STOP", "content": {"parts": [{"text": "Problem: export fails"}]}}]}
        with override_settings(AI_SUMMARY_PROVIDER="gemini", GEMINI_API_KEY="test-key", GEMINI_SUMMARY_MODEL="gemini-2.5-flash-lite"), patch("apps.tickets.ai_summary.requests.post", return_value=response) as post:
            result = self.client.post(url, {}, format="json")
            self.assertEqual(result.status_code, 200)
            self.assertEqual(result.data["description"], "Problem: export fails")
            self.assertEqual(post.call_args.kwargs["headers"], {"x-goog-api-key": "test-key"})
            self.assertNotIn("test-key", post.call_args.args[0])
            self.assertEqual(json.loads(post.call_args.kwargs["json"]["contents"][0]["parts"][0]["text"])["messages"][0]["body"], "Export fails")
            response.json.return_value = {"candidates": [{"finishReason": "SAFETY"}]}
            self.assertEqual(self.client.post(url, {}, format="json").status_code, 503)
        self.assertFalse(EngineeringTicket.objects.exists())

    def test_only_one_referral_even_after_resolution_and_append_update(self):
        pk = self.refer()
        row = EngineeringTicket.objects.get(pk=pk)
        row.status = "resolved"
        row.result = "Earlier fix"
        row.save()
        response = self.client.post(self.list_url, {"support_ticket_id": self.ticket.pk, "description": "Another referral"}, format="json")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["id"], pk)
        update = self.client.post(reverse("tickets:engineering-update", args=[pk]), {"body": "Customer reports error 502 after login"}, format="json")
        self.assertEqual(update.status_code, 201)
        self.assertEqual(update.data["status"], "pending")
        self.assertEqual(update.data["result"], "Earlier fix")
        self.assertEqual(update.data["updates"][0]["author"]["id"], self.agent.pk)
        self.assertEqual(EngineeringTicket.objects.count(), 1)
        self.client.force_login(self.engineer)
        self.assertEqual(self.client.get(reverse("tickets:engineering-detail", args=[pk])).data["updates"][0]["body"], "Customer reports error 502 after login")
        self.assertEqual(self.client.post(reverse("tickets:engineering-update", args=[pk]), {"body": "Not support"}, format="json").status_code, 403)

    def test_referred_support_filter(self):
        pk = self.refer()
        EngineeringTicket.objects.filter(pk=pk).update(status="resolved", result="Fixed")
        response = self.client.get(reverse("tickets:list"), {"status": "all", "ownership": "engineering"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["count"], 1)
        self.assertEqual(response.data["results"][0]["id"], self.ticket.pk)
        EngineeringTicket.objects.all().delete()
        self.assertEqual(self.client.get(reverse("tickets:list"), {"status": "all", "ownership": "engineering"}).data["count"], 0)

    def test_rich_documents_permissions_and_safe_formatting(self):
        pk = self.refer()
        url = reverse("tickets:engineering-detail", args=[pk])
        document = {"type": "doc", "content": [{"type": "paragraph", "content": [{"type": "text", "text": "Updated investigation", "marks": [{"type": "bold"}, {"type": "textStyle", "attrs": {"color": "#1e40af", "fontSize": "18px", "fontFamily": "Arial", "backgroundImage": "url(evil)"}}]}]}]}
        self.assertEqual(self.client.patch(url, {"description_doc": document}, format="json").status_code, 403)
        self.client.force_login(self.engineer)
        self.assertEqual(self.client.patch(url, {"description_doc": document}, format="json").status_code, 403)
        self.client.patch(url, {"assigned_to": self.engineer.pk}, format="json")
        response = self.client.patch(url, {"description_doc": document, "result_doc": document}, format="json")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["description"], "Updated investigation")
        self.assertEqual(response.data["result"], "Updated investigation")
        attrs = response.data["description_doc"]["content"][0]["content"][0]["marks"][1]["attrs"]
        self.assertEqual(attrs, {"color": "#1e40af", "fontFamily": "Arial", "fontSize": "18px"})
        invalid = {"type": "doc", "content": [{"type": "script", "text": "alert(1)"}]}
        self.assertEqual(self.client.patch(url, {"description_doc": invalid}, format="json").status_code, 400)
        self.assertEqual(self.client.get(url).data["description"], "Updated investigation")
        response = self.client.patch(url, {"status": "resolved", "result_doc": document}, format="json")
        self.assertEqual(response.status_code, 200)

    def test_referral_customer_details_links_and_screenshots(self):
        import base64
        from .models import TicketScreenshot
        self.client.force_login(self.agent)
        image = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+jCFEAAAAASUVORK5CYII=")
        upload = self.client.post(reverse("tickets:screenshots", args=[self.ticket.pk]),
            {"filename": "export.png", "mime_type": "image/png", "data": base64.b64encode(image).decode()}, format="json")
        self.assertEqual(upload.status_code, 201)
        self.assertEqual(upload.data["source"], "support")
        self.assertEqual(self.client.get(upload.data["url"]).content, image)
        response = self.client.post(self.list_url, {"support_ticket_id": self.ticket.pk, "description": "Export failure", "customer_name": "Ada", "customer_company": "Acme", "linked_urls": ["https://example.com/export"]}, format="json")
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.data["customer"], {"name": "Ada", "company": "Acme", "email": self.ticket.customer_email})
        self.assertEqual(response.data["linked_urls"], ["https://example.com/export"])
        self.assertEqual(response.data["screenshots"][0]["id"], upload.data["id"])
        self.client.force_login(self.engineer)
        self.assertEqual(self.client.get(upload.data["url"]).status_code, 200)
        self.assertEqual(self.client.post(reverse("tickets:screenshots", args=[self.ticket.pk]), {"import_customer": True}, format="json").status_code, 403)
        other = Organization.objects.create(name="Foreign", is_active=True)
        self.ticket.organization = other
        self.ticket.save()
        self.assertEqual(self.client.get(upload.data["url"]).status_code, 404)

    def test_referral_rejects_unsafe_url_and_invalid_image(self):
        response = self.client.post(self.list_url, {"support_ticket_id": self.ticket.pk, "description": "Issue", "linked_urls": ["javascript:alert(1)"]}, format="json")
        self.assertEqual(response.status_code, 400)
        response = self.client.post(reverse("tickets:screenshots", args=[self.ticket.pk]), {"filename": "bad.svg", "mime_type": "image/svg+xml", "data": "PHN2Zz4="}, format="json")
        self.assertEqual(response.status_code, 400)

    def test_customer_screenshot_indexed_from_gmail(self):
        from .models import TicketMessage, TicketScreenshot
        from .screenshots import index_images
        message = TicketMessage.objects.create(ticket=self.ticket, sender_email="customer@example.com", body="Screenshot", occurred_at=timezone.now())
        index_images(self.ticket, message, {"parts": [{"mimeType": "image/png", "filename": "customer.png", "body": {"attachmentId": "remote1", "size": 128}}]})
        index_images(self.ticket, message, {"parts": [{"mimeType": "image/png", "filename": "customer.png", "body": {"attachmentId": "remote1", "size": 128}}]})
        self.assertEqual(TicketScreenshot.objects.count(), 1)
        self.assertIsNone(TicketScreenshot.objects.get().uploaded_by_id)

    def test_engineering_comments_mentions_images_and_edits(self):
        from uuid import uuid4
        import base64
        from .models import EngineeringComment, EngineeringNotification
        pk = self.refer()
        url = reverse("tickets:engineering-comments", args=[pk])
        payload = {"body": "Please check @Engineer", "mentions": [self.engineer.pk], "request_id": str(uuid4()),
            "images": [{"filename": "proof.png", "mime_type": "image/png", "data": "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+jCFEAAAAASUVORK5CYII="}]}
        response = self.client.post(url, payload, format="json")
        self.assertEqual(response.status_code, 201)
        comment_id = response.data["id"]
        image_url = response.data["images"][0]["url"]
        self.assertEqual(self.client.post(url, payload, format="json").status_code, 200)
        self.assertEqual(EngineeringComment.objects.count(), 1)
        self.assertEqual(EngineeringNotification.objects.filter(kind="mention", recipient=self.engineer).count(), 1)
        self.assertEqual(self.client.get(image_url).status_code, 200)
        edit_url = reverse("tickets:engineering-comment", args=[comment_id])
        self.client.force_login(self.engineer)
        self.assertFalse(self.client.get(url).data["results"][0]["can_edit"])
        self.assertEqual(self.client.patch(edit_url, {"body": "Changed", "expected_version": 1}, format="json").status_code, 403)
        self.assertEqual(self.client.get(reverse("tickets:engineering-notifications")).data["results"][0]["kind"], "mention")
        self.client.force_login(self.agent)
        edit = {"body": "Updated @Engineer", "mentions": [self.engineer.pk], "expected_version": 1}
        response = self.client.patch(edit_url, edit, format="json")
        self.assertEqual(response.status_code, 200)
        self.assertIsNotNone(response.data["edited_at"])
        self.assertEqual(len(response.data["images"]), 1)
        self.assertEqual(EngineeringNotification.objects.filter(kind="mention").count(), 1)
        self.assertEqual(self.client.patch(edit_url, edit, format="json").status_code, 409)
        other = Organization.objects.create(name="Another org", is_active=True)
        foreign = self.member("foreign-engineer@example.com", organization=other, role="engineer")
        self.assertEqual(self.client.post(url, {"body": "Test", "mentions": [foreign.pk], "request_id": str(uuid4())}, format="json").status_code, 400)
        from apps.subscriptions.models import Subscription
        Subscription.objects.create(organization=other, starts_at=self.subscription.starts_at, ends_at=self.subscription.ends_at)
        self.client.force_login(foreign)
        self.assertEqual(self.client.get(url).status_code, 404)
        self.assertEqual(self.client.get(image_url).status_code, 404)
        self.assertEqual(self.client.patch(edit_url, {"body": "X", "expected_version": 2}, format="json").status_code, 404)
