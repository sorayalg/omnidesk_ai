from datetime import datetime, timedelta, timezone as dt_timezone

from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from apps.organizations.models import Organization
from .assignment import assign_ticket
from .models import Ticket, TicketResolution
from .test_assignment import AssignmentSetup


class TicketAnalyticsTests(AssignmentSetup, TestCase):
    def resolve(self, user=None, status="resolved"):
        self.client.force_login(user or self.admin)
        return self.client.patch(reverse("tickets:detail", args=[self.ticket.pk]), {"status": status}, format="json")

    def analytics(self, **params):
        return self.client.get(reverse("tickets:analytics"), params)

    def drilldown(self, member, **params):
        return self.client.get(reverse("tickets:member-analytics", args=[member.pk]), params)

    def test_resolution_credit_belongs_to_resolver_not_assignee(self):
        assign_ticket(self.admin, self.ticket.pk, self.agent.pk, 0)
        self.assertEqual(self.resolve().status_code, 204)
        self.assertEqual(TicketResolution.objects.get().resolved_by_id, self.admin.pk)
        data = self.analytics().data
        rows = {row["id"]: row for row in data["results"]}
        self.assertEqual(rows[self.admin.pk]["resolved_tickets"], 1)
        self.assertEqual(rows[self.agent.pk]["resolved_tickets"], 0)
        self.assertEqual(rows[self.agent.pk]["assigned_open"], 0)
        self.assertEqual(data["summary"]["resolved_tickets"], 1)

    def test_repeat_resolve_is_idempotent_and_reopen_preserves_history(self):
        self.resolve()
        self.resolve()
        self.assertEqual(TicketResolution.objects.count(), 1)
        self.resolve(status="pending")
        self.assertEqual(self.analytics().data["summary"]["resolved_tickets"], 1)
        self.resolve()
        self.assertEqual(TicketResolution.objects.count(), 2)
        self.assertEqual(self.analytics().data["summary"]["resolved_tickets"], 1)
        rows = {row["id"]: row for row in self.analytics().data["results"]}
        self.assertEqual(rows[self.admin.pk]["resolved_tickets"], 1)

    def test_date_boundaries_use_organization_timezone(self):
        self.organization.timezone = "Asia/Tehran"
        self.organization.save()
        # 20:30 UTC is midnight on the next calendar day in Tehran.
        start = datetime(2026, 11, 19, 20, 30, tzinfo=dt_timezone.utc)
        for when in (start - timedelta(microseconds=1), start, start + timedelta(days=1)):
            TicketResolution.objects.create(ticket=self.ticket, resolved_by=self.agent, resolved_at=when)
        data = self.analytics(**{"from": "2026-11-20", "to": "2026-11-20"}).data
        rows = {row["id"]: row for row in data["results"]}
        self.assertEqual(rows[self.agent.pk]["resolved_tickets"], 1)
        self.assertEqual(rows[self.agent.pk]["last_resolved_at"], start)
        self.assertEqual(data["timezone"], "Asia/Tehran")

    def test_assigned_workload_is_current_and_not_restricted_to_resolution_period(self):
        assign_ticket(self.admin, self.ticket.pk, self.agent.pk, 0)
        old = timezone.now() - timedelta(days=400)
        Ticket.objects.filter(pk=self.ticket.pk).update(assigned_at=old)
        data = self.analytics().data
        row = next(row for row in data["results"] if row["id"] == self.agent.pk)
        self.assertEqual(row["assigned_open"], 1)
        self.assertEqual(row["assigned_since"], old)
        self.assertEqual(self.drilldown(self.agent, kind="assigned").data["count"], 1)

    def test_legacy_resolution_is_unattributed_not_backfilled(self):
        Ticket.objects.filter(pk=self.ticket.pk).update(status="resolved", resolved_at=timezone.now())
        data = self.analytics().data
        self.assertEqual(data["summary"]["unattributed_resolved"], 1)
        self.assertEqual(data["summary"]["resolved_tickets"], 0)
        self.assertFalse(TicketResolution.objects.exists())
        self.resolve()  # Re-saving resolved cannot fabricate historical credit.
        self.assertFalse(TicketResolution.objects.exists())

    def test_inactive_members_keep_their_resolution_history(self):
        self.resolve(self.agent)
        type(self.agent).objects.filter(pk=self.agent.pk).update(is_active=False)
        self.client.force_login(self.admin)
        data = self.analytics().data
        row = next(row for row in data["results"] if row["id"] == self.agent.pk)
        self.assertEqual(row["resolved_tickets"], 1)
        self.assertFalse(row["is_active"])
        self.assertEqual(self.drilldown(self.agent, kind="resolved").data["count"], 1)

    def test_all_org_roles_can_read_and_foreign_members_are_not_found(self):
        foreign_org = Organization.objects.create(name="Other", is_active=True)
        foreign = type(self.agent).objects.create_user("foreign@example.com", organization=foreign_org,
            role="agent", is_active=True, email_verified_at=timezone.now())
        other_ticket = Ticket.objects.create(organization=foreign_org, mailbox=self.mailbox, gmail_thread_id="foreign",
            subject="Private", customer_email="private@example.com", last_message_at=timezone.now())
        TicketResolution.objects.create(ticket=other_ticket, resolved_by=foreign)
        for role in ("admin", "manager", "agent"):
            self.agent.role = role
            self.agent.save()
            self.client.force_login(self.agent)
            response = self.analytics()
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.data["summary"]["resolved_tickets"], 0)
            self.assertNotIn(foreign.pk, [row["id"] for row in response.data["results"]])
            self.assertEqual(self.drilldown(foreign).status_code, 404)

    def test_resolved_drilldown_is_unique_even_after_multiple_resolutions(self):
        self.resolve(self.agent)
        self.resolve(self.admin, status="pending")
        self.resolve(self.agent)
        response = self.drilldown(self.agent, kind="resolved")
        self.assertEqual(response.data["count"], 1)
        self.assertEqual(response.data["results"][0]["id"], self.ticket.pk)

    def test_invalid_dates_pages_and_categories_are_rejected(self):
        for params in ({"from": "bad"}, {"from": "2026-12-01", "to": "2026-11-01"},
            {"from": "2020-01-01", "to": "2026-11-20"}, {"page": "bad"}, {"page": "0"}, {"to": "9999-12-31"}):
            self.assertEqual(self.analytics(**params).status_code, 400)
        self.assertEqual(self.drilldown(self.agent, kind="bad").status_code, 400)

    def test_expired_subscription_and_anonymous_requests_denied(self):
        self.subscription.ends_at = timezone.now() - timedelta(days=1)
        self.subscription.save()
        self.assertEqual(self.analytics().status_code, 403)
        self.client.logout()
        self.assertEqual(self.analytics().status_code, 403)

    def test_member_pagination_is_bounded(self):
        for index in range(25):
            self.member(f"member{index}@example.com")
        first = self.analytics().data
        second = self.analytics(page=2).data
        self.assertEqual(first["count"], 28)
        self.assertEqual(len(first["results"]), 25)
        self.assertEqual(len(second["results"]), 3)
        self.assertFalse({row["id"] for row in first["results"]} & {row["id"] for row in second["results"]})
