"""Optional real-browser regression check using an isolated Django test database.

Install playwright in the Python environment first. On Windows this uses the
installed Edge browser; elsewhere install Playwright Chromium before running.
Run from the repository root: python frontend/tests/browser_smoke.py
"""
import os
import sys
import tempfile
from datetime import timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
os.environ["DJANGO_SETTINGS_MODULE"] = "config.test_settings"

import django

django.setup()

from django.contrib.staticfiles.testing import StaticLiveServerTestCase
from django.core import mail
from django.test.runner import DiscoverRunner
from django.utils import timezone
from playwright.sync_api import expect, sync_playwright

from apps.accounts.models import CustomUser
from apps.invitations.models import Invitation
from apps.organizations.models import Organization
from apps.subscriptions.models import Subscription


class FrontendBrowserTests(StaticLiveServerTestCase):
    def setUp(self):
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
            expect(page.locator("tbody tr")).to_have_count(50)
            page.get_by_role("button", name="Next", exact=True).click()
            expect(page.locator("tbody tr")).to_have_count(1)
            page.get_by_role("button", name="Previous", exact=True).click()
            expect(page.locator("tbody tr")).to_have_count(50)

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
            expect(page.get_by_text("Team invitations are unavailable. Check your organization status, subscription, and administrator permissions.")).to_be_visible()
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


if __name__ == "__main__":
    raise SystemExit(bool(DiscoverRunner(verbosity=1).run_tests(["__main__.FrontendBrowserTests"])))
