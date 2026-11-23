"""Capture the real application with synthetic data in an isolated test database.

Run from the repository root after building frontend assets:
    python frontend/tests/capture_portfolio.py
Requires Playwright and installed Edge on Windows (Chromium elsewhere).
"""
import sys
from datetime import timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from browser_smoke import (FrontendBrowserTests, SerialBrowserHandler,
                          StaticLiveServerTestCase, DiscoverRunner, timezone,
                          CustomUser, sync_playwright, expect)
from apps.tickets.models import GmailMailbox, Ticket, TicketMessage, EngineeringTicket
from apps.calendar.models import CalendarEvent

ROOT = Path(__file__).resolve().parents[2]
OUTPUT = ROOT / "docs" / "media"


class PortfolioCapture(StaticLiveServerTestCase):
    static_handler = SerialBrowserHandler
    setUp = FrontendBrowserTests.setUp
    launch = FrontendBrowserTests.launch
    login = FrontendBrowserTests.login

    def test_capture(self):
        OUTPUT.mkdir(parents=True, exist_ok=True)
        self.organization.name = "Northstar Studio"
        self.organization.save(update_fields=["name"])
        engineer = CustomUser.objects.create_user(
            "engineer@example.com", first_name="Jamie", last_name="Chen",
            organization=self.organization, role="engineer", is_active=True,
            email_verified_at=timezone.now(),
        )
        mailbox = GmailMailbox.objects.create(
            organization=self.organization, email="support@example.com",
            connected_by=self.admin, history_id="demo", connected_at=timezone.now(),
            is_active=False,
        )
        for i, (subject, status) in enumerate([
            ("Monthly export stops before completion", "pending"),
            ("Clarification about workspace roles", "first_replied"),
            ("Calendar meeting link is working", "resolved"),
        ]):
            ticket = Ticket.objects.create(
                organization=self.organization, mailbox=mailbox, gmail_thread_id=f"sample-{i}",
                subject=subject, customer_email=f"customer{i}@example.com",
                customer_name=["Jordan Lee", "Morgan Reed", "Taylor Smith"][i],
                customer_company="Example Company", status=status,
                last_message_at=timezone.now(), assigned_to=self.admin,
            )
            TicketMessage.objects.create(
                ticket=ticket, gmail_message_id=f"message-{i}",
                sender_email=ticket.customer_email,
                body="Our monthly export stops halfway through. We can reproduce it with the November report. Could your team investigate?" if i == 0 else "Thank you for your help with our workspace.",
                occurred_at=timezone.now(),
            )
            EngineeringTicket.objects.create(
                support_ticket=ticket, description="Investigate the customer report, reproduce the issue, and document findings.",
                created_by=self.admin, assigned_to=engineer,
                status=["in_progress", "queued", "resolved"][i],
                priority=["high", "normal", "low"][i],
                result="Validation complete; findings shared with support." if i == 2 else "",
            )
        start = timezone.now().replace(hour=13, minute=0, second=0, microsecond=0)
        CalendarEvent.objects.create(owner=self.admin, organization=self.organization,
                                     title="Support and engineering sync", kind="meeting",
                                     starts_at=start, ends_at=start + timedelta(minutes=30),
                                     description="Review the export investigation and next steps.")
        with sync_playwright() as playwright:
            browser = self.launch(playwright)
            context = browser.new_context(viewport={"width": 1440, "height": 960},
                                          record_video_dir=str(OUTPUT / "recordings"),
                                          record_video_size={"width": 1440, "height": 960})
            page = context.new_page()
            errors = []
            page.on("pageerror", lambda error: errors.append(str(error)))
            # Presence is simulated; no live Redis or external accounts are needed.
            page.route("**/api/accounts/presence/", lambda route: route.fulfill(status=204))
            self.login(page)
            page.wait_for_url("**/dashboard/")
            for name, path, ready in [
                ("dashboard", "/dashboard/", "Welcome back, Alex"),
                ("support-inbox", "/tickets/", "Monthly export stops before completion"),
                ("engineering-board", "/engineering/", "Monthly export stops before completion"),
                ("calendar", "/calendar/", "Calendar"),
            ]:
                page.goto(self.live_server_url + path)
                if name == "support-inbox":
                    page.get_by_role("button", name=ready, exact=True).click()
                elif name == "calendar":
                    expect(page.get_by_role("heading", level=1)).to_be_visible()
                else:
                    expect(page.get_by_text(ready, exact=False).first).to_be_visible()
                page.evaluate("window.scrollTo(0, 0)")
                page.wait_for_timeout(1400)
                page.screenshot(path=str(OUTPUT / f"{name}.png"), full_page=True)
                page.wait_for_timeout(1600)
            video = page.video
            context.close()
            video.save_as(str(OUTPUT / "product-walkthrough.webm"))
            original = Path(video.path())
            if original.exists():
                original.unlink()
            browser.close()
            self.assertEqual(errors, [], "Browser errors occurred during capture")


if __name__ == "__main__":
    raise SystemExit(bool(DiscoverRunner(verbosity=1).run_tests(["__main__.PortfolioCapture"])))
