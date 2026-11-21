"""Optional real-browser regression check using an isolated Django test database.

Install playwright in the Python environment first. On Windows this uses the
installed Edge browser; elsewhere install Playwright Chromium before running.
Run from the repository root: python frontend/tests/browser_smoke.py
"""
import os
import sys
import tempfile
import base64
from unittest.mock import patch
from datetime import timedelta
from pathlib import Path
from threading import Lock

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
os.environ["DJANGO_SETTINGS_MODULE"] = "config.test_settings"

import django

django.setup()

from django.contrib.staticfiles.testing import StaticLiveServerTestCase
from django.contrib.staticfiles.handlers import StaticFilesHandler
from django.core import mail
from django.core.cache import cache
from django.test.runner import DiscoverRunner
from django.utils import timezone
from playwright.sync_api import expect, sync_playwright

from apps.accounts.models import CustomUser
from apps.invitations.models import Invitation
from apps.organizations.models import Organization
from apps.subscriptions.models import Subscription


class SerialBrowserHandler(StaticFilesHandler):
    """The in-memory SQLite connection is shared by live-server threads.

    Serialize complete requests to prevent another thread entering an assignment
    transaction on that connection. PostgreSQL concurrency has separate tests.
    """
    request_lock = Lock()

    def __call__(self, environ, start_response):
        with self.request_lock:
            response = super().__call__(environ, start_response)
            try:
                yield from response
            finally:
                if hasattr(response, "close"):
                    response.close()


class FrontendBrowserTests(StaticLiveServerTestCase):
    static_handler = SerialBrowserHandler
    def test_engineering_rich_editor_persists_formatting(self):
        from apps.tickets.models import GmailMailbox, Ticket, EngineeringTicket
        mailbox = GmailMailbox.objects.create(organization=self.organization, email="support@example.com", connected_by=self.admin,
            history_id="1", connected_at=timezone.now())
        support = Ticket.objects.create(organization=self.organization, mailbox=mailbox, gmail_thread_id="rich",
            subject="Readable engineering issue", customer_email="customer@example.com", last_message_at=timezone.now())
        ticket = EngineeringTicket.objects.create(support_ticket=support, created_by=self.admin, description="Original issue")
        engineer = CustomUser.objects.create_user("comment-engineer@example.com", "Strong-pass-927!", first_name="Sam",
            organization=self.organization, role="engineer", is_active=True, email_verified_at=timezone.now())
        with sync_playwright() as playwright:
            browser = self.launch(playwright)
            page = browser.new_page(viewport={"width":1440,"height":1000})
            errors=[]
            page.on("pageerror", lambda error: errors.append(str(error)))
            self.login(page)
            page.wait_for_url("**/dashboard/")
            page.goto(self.live_server_url+f"/engineering/?engineering={ticket.pk}")
            editor=page.get_by_role("textbox",name="Issue description",exact=True)
            expect(editor).to_have_attribute("contenteditable","true")
            editor.fill("Updated export investigation")
            editor.press("Control+a")
            page.get_by_role("button",name="Bold",exact=True).click()
            page.get_by_label("Issue description text color",exact=True).select_option("#1e40af")
            expect(editor.locator("strong")).to_have_text("Updated export investigation")
            page.get_by_role("button",name="Save changes",exact=True).click()
            expect(page.get_by_text("Changes saved.",exact=True)).to_be_visible()
            page.reload()
            editor=page.get_by_role("textbox",name="Issue description",exact=True)
            expect(editor.locator("strong")).to_have_text("Updated export investigation")
            self.assertIn("30, 64, 175",editor.locator("span[style]").first.evaluate("e=>getComputedStyle(e).color"))
            page.get_by_role("button",name="Investigation result",exact=True).click()
            page.get_by_role("textbox",name="Investigation result",exact=True).fill("Fixed the export timeout")
            page.get_by_role("button",name="History",exact=True).click()
            page.get_by_role("button",name="Investigation result",exact=True).click()
            expect(page.get_by_role("textbox",name="Investigation result",exact=True)).to_have_text("Fixed the export timeout")
            page.get_by_role("button",name="Resolve and notify support",exact=True).click()
            expect(page.get_by_role("textbox",name="Investigation result",exact=True)).to_have_attribute("contenteditable","false")
            comments=page.get_by_role("region",name="Engineering comments",exact=True)
            comments.get_by_role("textbox",name="Comment text",exact=True).fill("Investigating @Sa")
            comments.get_by_role("button",name="Sam",exact=True).click()
            comments.get_by_label("Comment images",exact=True).set_input_files({"name":"comment-proof.png","mimeType":"image/png","buffer":base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+jCFEAAAAASUVORK5CYII=")})
            comments.get_by_role("button",name="Post comment",exact=True).click()
            expect(comments.get_by_text("Investigating @Sam",exact=True)).to_be_visible()
            expect(comments.get_by_role("img",name="comment-proof.png",exact=True)).to_be_visible()
            comments.get_by_role("button",name="Edit comment",exact=True).click()
            comments.get_by_role("textbox",name="Edit comment",exact=True).fill("Updated findings @Sam")
            comments.get_by_role("button",name="Save comment",exact=True).click()
            expect(comments.get_by_text("Updated findings @Sam",exact=True)).to_be_visible()
            page.reload()
            expect(page.get_by_text("Updated findings @Sam",exact=True)).to_be_visible()
            context=browser.new_context()
            engineer_page=context.new_page()
            self.login(engineer_page,"comment-engineer@example.com")
            engineer_page.wait_for_url(self.live_server_url+"/")
            engineer_page.goto(self.live_server_url+f"/engineering/?engineering={ticket.pk}")
            expect(engineer_page.get_by_role("button",name="You were mentioned:",exact=False)).to_be_visible()
            expect(engineer_page.get_by_role("button",name="Edit comment",exact=True)).to_have_count(0)
            page.set_viewport_size({"width":390,"height":844})
            self.assertTrue(page.evaluate("document.documentElement.scrollWidth <= window.innerWidth"))
            self.assertEqual(errors,[])
            browser.close()

    def test_engineering_handoff_and_result(self):
        from apps.tickets.models import GmailMailbox, Ticket
        engineer = CustomUser.objects.create_user("engineer@example.com", "Strong-pass-927!", first_name="Sam",
            organization=self.organization, role="engineer", is_active=True, email_verified_at=timezone.now())
        mailbox = GmailMailbox.objects.create(organization=self.organization, email="support@example.com",
            connected_by=self.admin, history_id="1", connected_at=timezone.now())
        ticket = Ticket.objects.create(organization=self.organization, mailbox=mailbox, gmail_thread_id="engineering",
            subject="Investigate broken export", customer_email="customer@example.com", last_message_at=timezone.now())
        with sync_playwright() as playwright:
            browser = self.launch(playwright)
            page = browser.new_page(viewport={"width": 1440, "height": 1000})
            errors = []
            page.on("pageerror", lambda error: errors.append(str(error)))
            self.login(page)
            page.wait_for_url("**/dashboard/")
            page.goto(self.live_server_url + f"/tickets/?ticket={ticket.pk}")
            page.get_by_role("button", name="Refer to engineering", exact=True).click()
            page.route("**/engineering-summary/", lambda route: route.fulfill(json={"description": "Export fails on the final step", "message_count": 55}))
            page.get_by_role("button", name="Draft with AI", exact=True).click()
            expect(page.get_by_role("textbox", name="Issue description", exact=True)).to_have_value("Export fails on the final step")
            expect(page.get_by_text("Draft prepared from 55 messages.", exact=False)).to_be_visible()
            page.get_by_label("Company", exact=True).fill("Acme Customer")
            page.get_by_label("Customer name", exact=True).fill("Jamie")
            page.get_by_label("Related URL 1", exact=True).fill("https://example.com/export")
            def incomplete_upload_response(route):
                payload = route.request.post_data_json
                if isinstance(payload, dict) and "filename" in payload:
                    response = route.fetch()
                    route.fulfill(response=response, json={})
                else:
                    route.continue_()
            page.route("**/screenshots/", incomplete_upload_response)
            page.get_by_label("Add support screenshots", exact=True).set_input_files({"name": "support-proof.png", "mimeType": "image/png", "buffer": base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+jCFEAAAAASUVORK5CYII=")})
            expect(page.get_by_role("img", name="support-proof.png", exact=True)).to_be_visible()
            expect(page.get_by_role("dialog", name="Refer to engineering", exact=True)).to_be_visible()
            expect(page.get_by_text("Images refreshed from the ticket.", exact=False)).to_be_visible()
            scroll=page.get_by_test_id("referral-scroll")
            bounds=scroll.bounding_box()
            page.mouse.move(bounds["x"]+5,bounds["y"]+10)
            page.mouse.wheel(0,-10000)
            expect(page.get_by_label("Company", exact=True)).to_be_in_viewport()
            self.assertEqual(scroll.evaluate("element => element.scrollTop"), 0)
            self.assertEqual(page.get_by_role("dialog").evaluate("element => element.scrollTop"), 0)

            page.set_viewport_size({"width": 390, "height": 844})
            self.assertTrue(page.evaluate("document.documentElement.scrollWidth <= window.innerWidth"))
            page.set_viewport_size({"width": 1440, "height": 1000})

            page.get_by_role("button", name="Send to engineering", exact=True).click()
            link = page.get_by_role("link", name="Engineering ticket #", exact=False)
            expect(link).to_be_visible()
            link.click()
            expect(page.get_by_role("navigation").get_by_role("link",name="Support tickets",exact=True)).to_be_visible()
            expect(page.get_by_role("navigation").get_by_role("link",name="Engineering tickets",exact=True)).to_have_attribute("aria-current","page")
            expect(page.get_by_role("navigation").get_by_role("link",name="Team",exact=True)).to_be_visible()
            expect(page.get_by_text("Export fails on the final step", exact=True)).to_be_visible()
            expect(page.get_by_text("Acme Customer", exact=True)).to_be_visible()
            page.get_by_role("button", name="Images & links", exact=True).click()
            expect(page.get_by_role("img", name="support-proof.png", exact=True)).to_be_visible()
            expect(page.get_by_role("link", name="https://example.com/export", exact=True)).to_be_visible()
            page.get_by_role("button", name="Issue description", exact=True).click()

            context = browser.new_context(viewport={"width": 1440, "height": 1000})
            engineer_page = context.new_page()
            engineer_page.on("pageerror", lambda error: errors.append(str(error)))
            self.login(engineer_page, "engineer@example.com")
            engineer_page.wait_for_url(self.live_server_url + "/")
            engineer_page.goto(page.url)
            expect(engineer_page.get_by_role("navigation").get_by_role("link",name="Support tickets",exact=True)).to_be_visible()
            expect(engineer_page.get_by_role("navigation").get_by_role("link",name="Team",exact=True)).to_have_count(0)
            engineer_page.get_by_role("button", name="Assign to me", exact=True).click()
            engineer_page.get_by_role("button", name="Investigation result", exact=True).click()
            expect(engineer_page.get_by_role("textbox", name="Investigation result", exact=True)).to_have_attribute("contenteditable", "true")
            engineer_page.get_by_role("textbox", name="Investigation result", exact=True).fill("Fixed export timeout")
            engineer_page.get_by_role("button", name="Resolve and notify support").click()
            expect(engineer_page.get_by_role("textbox", name="Investigation result", exact=True)).to_have_attribute("contenteditable", "false")
            page.goto(self.live_server_url + f"/tickets/?ticket={ticket.pk}")
            expect(page.get_by_text("Fixed export timeout", exact=True)).to_be_visible()
            expect(page.get_by_role("button", name="Engineering result ready:", exact=False)).to_be_visible()
            page.set_viewport_size({"width": 390, "height": 844})
            self.assertTrue(page.evaluate("document.documentElement.scrollWidth <= window.innerWidth"))
            self.assertEqual(errors, [])
            browser.close()

    def test_inbox_tabs_show_all_awaiting_and_my_tickets(self):
        from apps.tickets.models import GmailMailbox, Ticket
        mailbox = GmailMailbox.objects.create(organization=self.organization, email="support@example.com",
            connected_by=self.admin, encrypted_credentials="test", history_id="1", connected_at=timezone.now(),
            last_synced_at=timezone.now() - timedelta(minutes=5))
        for index, (subject, status, owner) in enumerate([
            ("Waiting ticket", "pending", None), ("Answered ticket", "first_replied", self.admin),
            ("Closed ticket", "resolved", None),
        ]):
            Ticket.objects.create(organization=self.organization, mailbox=mailbox, gmail_thread_id=str(index),
                subject=subject, customer_email="customer@example.com", status=status, assigned_to=owner,
                last_message_at=timezone.now())
        with sync_playwright() as playwright:
            browser = self.launch(playwright)
            page = browser.new_page(viewport={"width": 1440, "height": 1000})
            self.login(page)
            page.wait_for_url("**/dashboard/")
            page.get_by_role("navigation").get_by_role("link", name="Tickets", exact=True).click()
            all_tab = page.get_by_role("tab", name="All tickets", exact=True)
            expect(all_tab).to_have_attribute("aria-selected", "true")
            expect(page.get_by_text("Email intake has not completed a sync recently. Check the worker; new tickets may be delayed.", exact=True)).to_be_visible()
            for subject in ("Waiting ticket", "Answered ticket", "Closed ticket"):
                expect(page.get_by_role("button", name=subject, exact=False)).to_be_visible()
            expect(page.get_by_role("button", name="Pending", exact=True)).to_have_count(0)
            page.get_by_role("tab", name="Awaiting reply", exact=True).click()
            expect(page.get_by_role("button", name="Waiting ticket", exact=False)).to_be_visible()
            expect(page.get_by_role("button", name="Answered ticket", exact=False)).to_have_count(0)
            expect(page.get_by_role("button", name="Closed ticket", exact=False)).to_have_count(0)
            page.get_by_role("tab", name="Assigned to me", exact=True).click()
            expect(page.get_by_role("button", name="Answered ticket", exact=False)).to_be_visible()
            expect(page.get_by_role("button", name="Waiting ticket", exact=False)).to_have_count(0)
            expect(page.get_by_role("button", name="Closed ticket", exact=False)).to_have_count(0)
            all_tab.click()
            all_tab.press("ArrowRight")
            expect(page.get_by_role("tab", name="Awaiting reply", exact=True)).to_be_focused()
            view_tab = page.get_by_role("tab", name="Shared inbox", exact=True)
            view_tab.focus()
            view_tab.press("End")
            expect(page.get_by_role("tab", name="Ticket analytics", exact=True)).to_have_attribute("aria-selected", "true")
            expect(page.get_by_role("heading", name="Company analytics", exact=True)).to_be_visible()
            page.get_by_role("tab", name="Ticket analytics", exact=True).press("Home")
            expect(page.get_by_role("tab", name="Shared inbox", exact=True)).to_have_attribute("aria-selected", "true")
            page.get_by_role("tab", name="All tickets", exact=True).click()
            expect(page.get_by_role("button", name="Closed ticket", exact=False)).to_be_visible()
            page.screenshot(path=str(Path(tempfile.gettempdir()) / "omnidesk-inbox-tabs-desktop.png"), full_page=True)
            page.set_viewport_size({"width": 390, "height": 844})
            self.assertTrue(page.evaluate("document.documentElement.scrollWidth <= innerWidth"))
            page.screenshot(path=str(Path(tempfile.gettempdir()) / "omnidesk-inbox-tabs-mobile.png"), full_page=True)
            browser.close()

    def test_shared_ticket_inbox_reply_resolve_and_mobile_layout(self):
        from apps.tickets.models import GmailMailbox, Ticket
        from apps.tickets.services import ingest
        mailbox = GmailMailbox.objects.create(organization=self.organization, email="support@example.com",
            connected_by=self.admin, encrypted_credentials="test", history_id="1",
            connected_at=timezone.now() - timedelta(minutes=1))
        ingest(mailbox, {"id": "incoming1", "threadId": "thread1", "labelIds": ["INBOX"],
            "internalDate": str(int(timezone.now().timestamp() * 1000)), "payload": {
                "mimeType": "text/plain", "headers": [
                    {"name": "From", "value": "Customer <customer@example.com>"},
                    {"name": "Subject", "value": "A support question"},
                    {"name": "Message-ID", "value": "<incoming@example.com>"}],
                "body": {"data": base64.urlsafe_b64encode(b"Can you help me?").decode()}}})
        agent = CustomUser.objects.create_user("casey@example.com", "Strong-pass-927!", first_name="Casey", last_name="Lane",
            organization=self.organization, role="agent", is_active=True, email_verified_at=timezone.now())
        with sync_playwright() as playwright, patch("apps.tickets.services.Gmail") as gateway:
            gateway.return_value.send.return_value = {"id": "sent1"}
            browser = self.launch(playwright)
            page = browser.new_page(viewport={"width": 1440, "height": 1100})
            errors = []
            page.on("pageerror", lambda error: errors.append(str(error)))
            self.login(page)
            page.wait_for_url("**/dashboard/")
            page.get_by_role("navigation").get_by_role("link", name="Tickets", exact=True).click()
            try:
                page.get_by_role("button", name="A support question", exact=False).wait_for(timeout=10000)
            except Exception:
                responses = []
                for endpoint in ("/api/tickets/", "/api/tickets/mailboxes/"):
                    response = page.request.get(self.live_server_url + endpoint)
                    responses.append((endpoint, response.status, response.text()[:1000]))
                self.fail(f"Ticket view failed: {page.locator('body').inner_text()} | JavaScript errors: {errors} | API: {responses}")
            page.get_by_role("button", name="A support question", exact=False).click()
            expect(page.get_by_text("Can you help me?", exact=True).last).to_be_visible()
            page.get_by_label("Assign ticket to", exact=True).select_option(str(agent.pk))
            expect(page.get_by_test_id("ticket-assignee")).to_have_text("Casey Lane")
            page.get_by_label("Reply", exact=True).fill("We can help you.")
            with page.expect_response(lambda response: response.url.endswith("/reply/") and response.request.method == "POST") as reply_response:
                page.get_by_role("button", name="Send reply", exact=True).click()
            self.assertEqual(reply_response.value.status, 200)
            expect(page.get_by_text("We can help you.", exact=True).last).to_be_visible()
            expect(page.get_by_role("heading", name="A support question")).to_be_visible()
            expect(page.get_by_text("First replied", exact=True).last).to_be_visible()
            gateway.return_value.send.assert_called_once()
            expect(page.get_by_text("Alex Morgan", exact=True).last).to_be_visible()
            page.get_by_label("Assign ticket to", exact=True).select_option("")
            expect(page.get_by_test_id("ticket-assignee")).to_have_text("Unassigned")
            agent_page = browser.new_page(viewport={"width": 1360, "height": 1000})
            self.login(agent_page, "casey@example.com")
            agent_page.wait_for_url(self.live_server_url + "/")
            agent_page.get_by_role("link", name="Tickets", exact=True).click()
            agent_page.get_by_role("button", name="A support question", exact=False).click()
            expect(agent_page.get_by_label("Assign ticket to", exact=True)).to_have_count(0)
            agent_page.get_by_role("button", name="Assign to me", exact=True).click()
            expect(agent_page.get_by_test_id("ticket-assignee")).to_have_text("Casey Lane")
            expect(agent_page.get_by_role("button", name="Release ticket", exact=True)).to_be_visible()
            page.reload()
            page.get_by_role("button", name="A support question", exact=False).click()
            expect(page.get_by_test_id("ticket-assignee")).to_have_text("Casey Lane")
            page.screenshot(path=str(Path(tempfile.gettempdir()) / "omnidesk-tickets-desktop.png"), full_page=True)
            page.get_by_role("button", name="Mark resolved", exact=True).click()
            expect(page.get_by_role("button", name="Reopen", exact=True)).to_be_visible()
            page.set_viewport_size({"width": 390, "height": 844})
            self.assertTrue(page.evaluate("document.documentElement.scrollWidth <= innerWidth"))
            page.screenshot(path=str(Path(tempfile.gettempdir()) / "omnidesk-tickets-mobile.png"), full_page=True)
            page.set_viewport_size({"width": 1440, "height": 1100})
            page.get_by_role("tab", name="Ticket analytics", exact=True).click()
            analytics = page.get_by_role("table", name="Analytics", exact=True)
            admin_row = analytics.get_by_role("row").filter(has_text="admin@example.com")
            expect(admin_row.get_by_role("cell").last).to_have_text("1")
            expect(analytics.get_by_role("columnheader", name="Pending now", exact=True)).to_have_count(0)
            expect(analytics.get_by_role("columnheader", name="Last resolved in period", exact=True)).to_have_count(0)
            expect(analytics.get_by_role("columnheader", name="Total resolved", exact=True)).to_be_visible()
            expect(page.get_by_label("From date", exact=True)).to_have_count(0)
            expect(page.get_by_role("heading", name="Company analytics", exact=True)).to_be_visible()
            page.screenshot(path=str(Path(tempfile.gettempdir()) / "omnidesk-analytics-desktop.png"), full_page=True)
            page.set_viewport_size({"width": 390, "height": 844})
            self.assertTrue(page.evaluate("document.documentElement.scrollWidth <= innerWidth"))
            page.screenshot(path=str(Path(tempfile.gettempdir()) / "omnidesk-analytics-mobile.png"), full_page=True)
            page.get_by_role("link", name="Open activity profile: Casey Lane", exact=True).click()
            page.wait_for_url("**/tickets/analytics/**")
            expect(page.get_by_role("heading", name="Casey Lane", exact=True)).to_be_visible()
            expect(page.get_by_test_id("activity-assigned_week")).to_have_text("1")
            expect(page.get_by_test_id("activity-pending")).to_have_text("0")
            expect(page.get_by_role("img", name="Activity trend", exact=True)).to_be_visible()
            page.set_viewport_size({"width": 1440, "height": 1100})
            page.screenshot(path=str(Path(tempfile.gettempdir()) / "omnidesk-member-activity-desktop.png"), full_page=True)
            page.get_by_label("Reporting period", exact=True).select_option("month")
            page.get_by_label("Month", exact=True).select_option("10")
            page.get_by_label("Year", exact=True).fill("2020")
            page.get_by_role("button", name="Apply period", exact=True).click()
            expect(page.get_by_test_id("activity-assigned_week")).to_have_text("0")
            page.get_by_label("Reporting period", exact=True).select_option("year")
            page.get_by_label("Year", exact=True).fill("2024")
            page.get_by_role("button", name="Apply period", exact=True).click()
            expect(page.get_by_test_id("activity-assigned_week")).to_have_text("0")
            page.get_by_label("Reporting period", exact=True).select_option("custom")
            page.get_by_label("From date", exact=True).fill("2020-01-01")
            page.get_by_label("To date", exact=True).fill("2020-01-31")
            page.get_by_role("button", name="Apply period", exact=True).click()
            expect(page.get_by_test_id("activity-assigned_week")).to_have_text("0")
            page.get_by_label("Reporting period", exact=True).select_option("this_week")
            page.get_by_role("button", name="Apply period", exact=True).click()
            expect(page.get_by_test_id("activity-assigned_week")).to_have_text("1")
            page.get_by_role("button", name="Previous week", exact=True).click()
            expect(page.get_by_test_id("activity-assigned_week")).to_have_text("0")
            page.get_by_role("button", name="Next week", exact=True).click()
            expect(page.get_by_test_id("activity-assigned_week")).to_have_text("1")
            page.get_by_role("button", name="A support question", exact=False).click()
            expect(page.get_by_test_id("ticket-assignee")).to_have_text("Casey Lane")
            page.set_viewport_size({"width": 390, "height": 844})
            self.assertTrue(page.evaluate("document.documentElement.scrollWidth <= innerWidth"))
            page.screenshot(path=str(Path(tempfile.gettempdir()) / "omnidesk-member-activity-mobile.png"), full_page=True)
            self.assertEqual(errors, [])
            browser.close()
        self.assertEqual(Ticket.objects.get().status, "resolved")

    def setUp(self):
        cache.clear()
        self.organization = Organization.objects.create(name="Acme Studio", is_active=True)
        self.admin = CustomUser.objects.create_user(
            "admin@example.com", "Strong-pass-927!", first_name="Alex", last_name="Morgan",
            organization=self.organization, role="admin", is_active=True,
            email_verified_at=timezone.now(),
        )
        Subscription.objects.create(
            organization=self.organization, starts_at=timezone.now() - timedelta(days=1),
            ends_at=timezone.now() + timedelta(days=30),
        )

    def launch(self, playwright):
        options = {"headless": True}
        if sys.platform == "win32":
            options["channel"] = "msedge"
        return playwright.chromium.launch(**options)

    def login(self, page, email="admin@example.com"):
        page.goto(self.live_server_url + "/login/")
        page.get_by_label("Work email").fill(email)
        page.get_by_label("Password", exact=True).fill("Strong-pass-927!")
        page.get_by_role("button", name="Sign in", exact=True).click()

    def test_login_dashboard_invitation_and_logout(self):
        with sync_playwright() as playwright:
            browser = self.launch(playwright)
            page = browser.new_page(viewport={"width": 1440, "height": 1100})
            errors = []
            page.on("pageerror", lambda error: errors.append(str(error)))
            self.login(page)
            page.wait_for_url("**/dashboard/")
            expect(page.get_by_role("heading", name="Welcome back, Alex")).to_be_visible()
            navigation = page.get_by_role("navigation", name="Workspace navigation")
            expect(page.locator("table")).to_have_count(0)
            expect(page.locator("aside").get_by_text("Organization workspace", exact=True)).to_have_count(0)
            expect(page.locator("aside").get_by_text("Acme Studio", exact=True)).to_have_count(1)
            navigation.get_by_role("link", name="Organization", exact=True).click()
            expect(page.get_by_role("heading", name="Organization", exact=True)).to_be_visible()
            expect(page.get_by_role("heading", name="Great work starts with", exact=False)).to_have_count(0)
            navigation.get_by_role("link", name="Subscription", exact=True).click()
            expect(page.get_by_role("heading", name="Subscription", exact=True).first).to_be_visible()
            page.reload()
            expect(navigation.get_by_role("link", name="Subscription", exact=True)).to_have_attribute("aria-current", "page")
            page.go_back()
            expect(page.get_by_role("heading", name="Organization", exact=True)).to_be_visible()
            navigation.get_by_role("link", name="Team", exact=True).click()
            expect(page.get_by_role("heading", name="Your team starts here")).to_be_visible()
            navigation.get_by_role("link", name="Overview", exact=True).click()
            invite = page.get_by_role("button", name="Invite a teammate", exact=True)
            self.assertEqual(invite.evaluate("el => getComputedStyle(el).backgroundColor"), "rgb(8, 121, 219)")
            invite.click()
            page.get_by_label("Work email").fill("teammate@example.com")
            page.get_by_role("button", name="Send invitation", exact=True).click()
            page.wait_for_url("**/dashboard/#team")
            expect(page.get_by_role("dialog")).not_to_be_visible()
            expect(page.get_by_role("cell", name="teammate@example.com", exact=True)).to_be_visible()
            expect(page.get_by_text("Invitation sent. Your teammate will receive an email to join your organization.")).to_be_visible()
            self.assertEqual(len(mail.outbox), 1)
            self.assertTrue(page.locator("aside img").evaluate("img => img.complete && img.naturalWidth > 0"))
            page.screenshot(path=str(Path(tempfile.gettempdir()) / "omnidesk-react-desktop.png"), full_page=True)
            page.set_viewport_size({"width": 390, "height": 844})
            self.assertTrue(page.evaluate("document.documentElement.scrollWidth <= innerWidth"))
            page.screenshot(path=str(Path(tempfile.gettempdir()) / "omnidesk-react-mobile.png"), full_page=True)
            page.on("dialog", lambda dialog: dialog.accept())
            page.get_by_role("button", name="Cancel invitation for teammate@example.com").click()
            expect(page.get_by_role("cell", name="Canceled", exact=True)).to_be_visible()
            page.get_by_role("button", name="Sign out", exact=True).click()
            page.wait_for_url("**/login/")
            self.assertEqual(errors, [])
            browser.close()

    def test_pagination_and_service_failures(self):
        Invitation.objects.bulk_create([
            Invitation(organization=self.organization, invited_by=self.admin,
                       email=f"agent{i}@example.com", role="agent", token_hash=f"{i:064x}",
                       expires_at=timezone.now() + timedelta(days=3))
            for i in range(51)
        ])
        with sync_playwright() as playwright:
            browser = self.launch(playwright)
            page = browser.new_page()
            self.login(page)
            page.wait_for_url("**/dashboard/")
            page.get_by_role("navigation").get_by_role("link", name="Team", exact=True).click()
            expect(page.get_by_role("table", name="Team invitations", exact=True).locator("tbody tr")).to_have_count(50)
            page.get_by_role("region", name="Team invitations", exact=True).get_by_role("button", name="Next", exact=True).click()
            expect(page.get_by_role("table", name="Team invitations", exact=True).locator("tbody tr")).to_have_count(1)
            page.get_by_role("region", name="Team invitations", exact=True).get_by_role("button", name="Previous", exact=True).click()
            expect(page.get_by_role("table", name="Team invitations", exact=True).locator("tbody tr")).to_have_count(50)

            def unavailable(route):
                route.fulfill(status=503, content_type="application/json", body="{}")

            page.route("**/api/invitations/", unavailable)
            page.get_by_role("button", name="Invite a teammate", exact=True).click()
            page.get_by_label("Work email").fill("new@example.com")
            page.get_by_role("button", name="Send invitation", exact=True).click()
            expect(page.get_by_text("Email delivery is unavailable. No invitation was created. Please try again later.")).to_be_visible()
            expect(page.get_by_role("dialog")).to_be_visible()
            page.get_by_role("button", name="Close invitation form").click()
            page.unroute("**/api/invitations/", unavailable)
            page.route("**/api/invitations/**", lambda route: route.fulfill(status=403, content_type="application/json", body="{}"))
            page.get_by_role("button", name="Refresh", exact=True).click()
            expect(page.get_by_text("Team management is unavailable. Check your organization status, subscription, and administrator permissions.")).to_be_visible()
            expect(page.get_by_role("button", name="Invite a teammate", exact=True)).to_be_disabled()
            expect(page.locator("table")).not_to_be_visible()
            browser.close()

    def test_member_account_has_no_admin_controls(self):
        CustomUser.objects.create_user(
            "member@example.com", "Strong-pass-927!", organization=self.organization,
            role="agent", is_active=True, email_verified_at=timezone.now(),
        )
        with sync_playwright() as playwright:
            browser = self.launch(playwright)
            page = browser.new_page()
            self.login(page, "member@example.com")
            page.wait_for_url(self.live_server_url + "/")
            expect(page.get_by_text("member@example.com", exact=True)).to_be_visible()
            expect(page.get_by_role("button", name="Invite a teammate", exact=True)).to_have_count(0)
            page.get_by_role("button", name="Sign out", exact=True).click()
            page.wait_for_url("**/login/")
            browser.close()

    def test_member_directory_statuses_pagination_and_recovery(self):
        CustomUser.objects.bulk_create([
            CustomUser(email=f"directory{i}@example.com", first_name="Team", last_name="Zed",
                       organization=self.organization, role="agent", is_active=True,
                       email_verified_at=timezone.now())
            for i in range(51)
        ])
        CustomUser.objects.create_user(
            "inactive@example.com", first_name="Inactive", last_name="Account",
            organization=self.organization, role="manager", is_active=False,
            email_verified_at=timezone.now(),
        )
        CustomUser.objects.create_user(
            "unverified@example.com", first_name="Unverified", last_name="Account",
            organization=self.organization, role="agent", is_active=False,
        )
        CustomUser.objects.create_user(
            "unnamed@example.com", organization=self.organization, role="agent",
            is_active=True, email_verified_at=timezone.now(),
        )
        other = Organization.objects.create(name="Other", is_active=True)
        CustomUser.objects.create_user(
            "foreign@example.com", organization=other, role="admin",
            is_active=True, email_verified_at=timezone.now(),
        )
        with sync_playwright() as playwright:
            browser = self.launch(playwright)
            page = browser.new_page(viewport={"width": 1440, "height": 1100})
            self.login(page)
            page.wait_for_url("**/dashboard/")
            page.get_by_role("navigation").get_by_role("link", name="Team", exact=True).click()
            region = page.get_by_role("region", name="Members", exact=True)
            table = page.get_by_role("table", name="Members", exact=True)
            expect(table.locator("tbody tr")).to_have_count(50)
            expect(table.get_by_role("cell", name="Alex Morgan", exact=True)).to_be_visible()
            expect(table.get_by_role("cell", name="Inactive", exact=True)).to_be_visible()
            expect(table.get_by_role("cell", name="Email not verified", exact=True)).to_be_visible()
            expect(table.get_by_role("cell", name="Name not provided", exact=True)).to_be_visible()
            expect(table.get_by_role("cell", name="Never signed in", exact=True).first).to_be_visible()
            expect(table.get_by_role("row").filter(has_text="admin@example.com").locator("time")).to_have_count(1)
            expect(table.get_by_role("cell", name="foreign@example.com", exact=True)).to_have_count(0)
            region.get_by_role("button", name="Next", exact=True).click()
            expect(table.locator("tbody tr")).to_have_count(5)
            region.get_by_role("button", name="Previous", exact=True).click()
            expect(table.locator("tbody tr")).to_have_count(50)

            def unavailable(route):
                route.fulfill(status=503, content_type="application/json", body="{}")

            page.route("**/api/accounts/members/**", unavailable)
            region.get_by_role("button", name="Refresh members", exact=True).click()
            expect(page.get_by_text("Unable to load members. Select Refresh to try again.")).to_be_visible()
            expect(table).to_have_count(0)
            page.unroute("**/api/accounts/members/**", unavailable)
            region.get_by_role("button", name="Refresh members", exact=True).click()
            expect(table.locator("tbody tr")).to_have_count(50)
            page.route("**/api/accounts/members/**", lambda route: route.fulfill(status=403, content_type="application/json", body="{}"))
            region.get_by_role("button", name="Refresh members", exact=True).click()
            expect(page.get_by_text("Team management is unavailable. Check your organization status, subscription, and administrator permissions.")).to_be_visible()
            expect(table).to_have_count(0)
            expect(page.get_by_role("button", name="Invite a teammate", exact=True)).to_be_disabled()
            browser.close()

    def test_manage_member_confirmation_deactivation_and_reactivation(self):
        CustomUser.objects.create_user(
            "casey@example.com", "Strong-pass-927!", first_name="Casey", last_name="Reed",
            organization=self.organization, role="agent", is_active=True,
            email_verified_at=timezone.now(),
        )
        with sync_playwright() as playwright:
            browser = self.launch(playwright)
            member_page = browser.new_page()
            self.login(member_page, "casey@example.com")
            member_page.wait_for_url(self.live_server_url + "/")
            page = browser.new_page()
            self.login(page)
            page.wait_for_url("**/dashboard/")
            page.get_by_role("navigation").get_by_role("link", name="Team", exact=True).click()
            table = page.get_by_role("table", name="Members", exact=True)
            row = table.get_by_role("row").filter(has_text="casey@example.com")
            row.get_by_role("button", name="Manage access for casey@example.com", exact=True).click()
            dialog = page.get_by_role("dialog", name="Manage member", exact=True)
            dialog.get_by_label("Role", exact=True).select_option("manager")
            page.once("dialog", lambda prompt: prompt.dismiss())
            dialog.get_by_role("button", name="Save changes", exact=True).click()
            expect(dialog).to_be_visible()
            expect(row.get_by_role("cell", name="Agent", exact=True)).to_be_visible()
            page.on("dialog", lambda prompt: prompt.accept())
            dialog.get_by_role("button", name="Save changes", exact=True).click()
            expect(dialog).not_to_be_visible()
            expect(row.get_by_role("cell", name="Manager", exact=True)).to_be_visible()
            row.get_by_role("button", name="Manage access for casey@example.com", exact=True).click()
            dialog.get_by_label("Account is active", exact=True).uncheck()
            dialog.get_by_role("button", name="Save changes", exact=True).click()
            expect(dialog).not_to_be_visible()
            expect(row.get_by_role("cell", name="Inactive", exact=True)).to_be_visible()
            expect(row.get_by_role("cell", name="Offline", exact=True)).to_be_visible()
            row.get_by_role("button", name="Manage access for casey@example.com", exact=True).click()
            dialog.get_by_label("Account is active", exact=True).check()
            dialog.get_by_role("button", name="Save changes", exact=True).click()
            expect(dialog).not_to_be_visible()
            expect(row.get_by_role("cell", name="Active", exact=True)).to_be_visible()
            member_page.goto(self.live_server_url + "/")
            member_page.wait_for_url("**/login/")
            self.login(member_page, "casey@example.com")
            member_page.wait_for_url(self.live_server_url + "/")
            expect(member_page.get_by_text("casey@example.com", exact=True)).to_be_visible()
            browser.close()

    def test_admin_handover_and_last_admin_guard_in_browser(self):
        CustomUser.objects.create_user(
            "successor@example.com", "Strong-pass-927!", first_name="Jordan", last_name="Reed",
            organization=self.organization, role="agent", is_active=True,
            email_verified_at=timezone.now(),
        )
        with sync_playwright() as playwright:
            browser = self.launch(playwright)
            page = browser.new_page()
            self.login(page)
            page.wait_for_url("**/dashboard/")
            page.get_by_role("navigation").get_by_role("link", name="Team", exact=True).click()
            page.on("dialog", lambda prompt: prompt.accept())
            page.get_by_role("button", name="Manage access for admin@example.com", exact=True).click()
            dialog = page.get_by_role("dialog", name="Manage member", exact=True)
            dialog.get_by_label("Role", exact=True).select_option("manager")
            dialog.get_by_role("button", name="Save changes", exact=True).click()
            expect(dialog.get_by_text("Keep at least one active, verified administrator. Promote another member before stepping down or deactivating this account.")).to_be_visible()
            dialog.get_by_role("button", name="Close member settings", exact=True).click()
            page.get_by_role("button", name="Manage access for successor@example.com", exact=True).click()
            dialog.get_by_label("Role", exact=True).select_option("admin")
            dialog.get_by_role("button", name="Save changes", exact=True).click()
            expect(dialog).not_to_be_visible()
            successor = browser.new_page()
            self.login(successor, "successor@example.com")
            successor.wait_for_url("**/dashboard/")
            expect(successor.get_by_role("heading", name="Welcome back, Jordan", exact=True)).to_be_visible()
            page.get_by_role("button", name="Manage access for admin@example.com", exact=True).click()
            dialog.get_by_label("Role", exact=True).select_option("manager")
            dialog.get_by_role("button", name="Save changes", exact=True).click()
            page.wait_for_url(self.live_server_url + "/")
            expect(page.get_by_role("button", name="Invite a teammate", exact=True)).to_have_count(0)
            successor.get_by_role("navigation").get_by_role("link", name="Team", exact=True).click()
            row = successor.get_by_role("table", name="Members", exact=True).get_by_role("row").filter(has_text="admin@example.com")
            expect(row.get_by_role("cell", name="Manager", exact=True)).to_be_visible()
            browser.close()

    def test_presence_heartbeat_and_automatic_directory_refresh(self):
        member = CustomUser.objects.create_user(
            "online@example.com", first_name="Online", last_name="Teammate",
            organization=self.organization, role="agent", is_active=True,
            email_verified_at=timezone.now(),
        )
        with sync_playwright() as playwright:
            browser = self.launch(playwright)
            page = browser.new_page()
            page.clock.install()
            heartbeats = []
            remote_online = True
            admin_devices = ["desktop", "mobile"]

            def heartbeat(route):
                self.assertEqual(route.request.method, "POST")
                self.assertEqual(route.request.post_data_json, {})
                self.assertTrue(route.request.headers.get("x-csrftoken"))
                heartbeats.append(route.request)
                route.fulfill(status=204)

            def members(route):
                response = route.fetch()
                data = response.json()
                for row in data["results"]:
                    row["presence"] = "online" if row["id"] == self.admin.pk or (row["id"] == member.pk and remote_online) else "offline"
                    row["devices"] = admin_devices if row["id"] == self.admin.pk else ["mobile"] if remote_online else []
                route.fulfill(response=response, json=data)

            page.route("**/api/accounts/presence/", heartbeat)
            page.route("**/api/accounts/members/**", members)
            page.goto(self.live_server_url + "/login/")
            self.assertEqual(len(heartbeats), 0)
            with page.expect_response("**/api/accounts/presence/"):
                self.login(page)
            page.wait_for_url("**/dashboard/")
            page.get_by_role("navigation").get_by_role("link", name="Team", exact=True).click()
            table = page.get_by_role("table", name="Members", exact=True)
            row = table.get_by_role("row").filter(has_text="online@example.com")
            expect(row.get_by_role("cell", name="Online", exact=True)).to_be_visible()
            expect(row.get_by_role("cell", name="Active", exact=True)).to_be_visible()
            expect(row.get_by_role("cell", name="Mobile", exact=True)).to_be_visible()
            admin_row = table.get_by_role("row").filter(has_text="admin@example.com")
            expect(admin_row.get_by_role("cell", name="Desktop, Mobile", exact=True)).to_be_visible()
            page.screenshot(path=str(Path(tempfile.gettempdir()) / "omnidesk-device-presence.png"), full_page=True)
            remote_online = False
            admin_devices = ["mobile"]
            with page.expect_request("**/api/accounts/presence/"):
                page.clock.fast_forward(31000)
            expect(row.get_by_role("cell", name="Offline", exact=True)).to_be_visible()
            expect(row.get_by_role("cell", name="Active", exact=True)).to_be_visible()
            expect(row.get_by_role("cell", name="Mobile", exact=True)).to_have_count(0)
            expect(admin_row.get_by_role("cell", name="Mobile", exact=True)).to_be_visible()
            expect(admin_row.get_by_role("cell", name="Desktop, Mobile", exact=True)).to_have_count(0)
            self.assertGreaterEqual(len(heartbeats), 2)
            page.get_by_role("button", name="Sign out", exact=True).click()
            page.wait_for_url("**/login/")
            count = len(heartbeats)
            page.clock.fast_forward(61000)
            self.assertEqual(len(heartbeats), count)
            browser.close()


if __name__ == "__main__":
    raise SystemExit(bool(DiscoverRunner(verbosity=1).run_tests(["__main__.FrontendBrowserTests"])))
