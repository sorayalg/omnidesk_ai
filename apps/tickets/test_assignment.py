from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from threading import Barrier

from django.db import close_old_connections
from django.test import TestCase, TransactionTestCase, skipUnlessDBFeature
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APIClient

from apps.accounts.models import CustomUser
from apps.accounts.test_member_management import MemberManagementSetup
from apps.organizations.models import Organization
from .assignment import AssignmentConflict, assign_ticket
from .models import GmailMailbox, Ticket, TicketMessage


class AssignmentSetup(MemberManagementSetup):
    def setUp(self):
        super().setUp()
        self.agent = self.member("agent@example.com", first_name="Casey", last_name="Lane")
        self.second = self.member("second@example.com", first_name="Jordan")
        self.mailbox = GmailMailbox.objects.create(organization=self.organization, email="support@example.com",
            connected_by=self.admin, encrypted_credentials="test", history_id="1", connected_at=timezone.now())
        self.ticket = Ticket.objects.create(organization=self.organization, mailbox=self.mailbox,
            gmail_thread_id="one", subject="Support question", customer_email="customer@example.com", last_message_at=timezone.now())

    def assignment(self, target, version=0, ticket=None):
        return self.client.patch(reverse("tickets:assignment", args=[(ticket or self.ticket).pk]),
            {"assigned_to": target, "expected_version": version}, format="json")


class TicketAssignmentTests(AssignmentSetup, TestCase):
    def test_all_statuses_and_pending_and_mine_filters_are_distinct(self):
        replied = Ticket.objects.create(organization=self.organization, mailbox=self.mailbox,
            gmail_thread_id="replied", subject="Replied", customer_email="customer@example.com",
            status="first_replied", assigned_to=self.agent, last_message_at=timezone.now())
        resolved = Ticket.objects.create(organization=self.organization, mailbox=self.mailbox,
            gmail_thread_id="resolved", subject="Resolved", customer_email="customer@example.com",
            status="resolved", assigned_to=self.second, last_message_at=timezone.now())
        self.client.force_login(self.agent)
        all_rows = self.client.get(reverse("tickets:list"), {"status": "all"}).data
        self.assertEqual(all_rows["count"], 2)
        self.assertEqual({row["id"] for row in all_rows["results"]}, {self.ticket.pk, replied.pk})
        awaiting = self.client.get(reverse("tickets:list"), {"status": "pending"}).data
        self.assertEqual([row["id"] for row in awaiting["results"]], [self.ticket.pk])
        mine = self.client.get(reverse("tickets:list"), {"status": "all", "ownership": "mine"}).data
        self.assertEqual([row["id"] for row in mine["results"]], [replied.pk])
        self.assertEqual(all_rows["tab_counts"]["all"],2)
        closed=self.client.get(reverse("tickets:list"),{"status":"resolved"}).data
        self.assertEqual([row["id"] for row in closed["results"]],[resolved.pk])
        self.assertEqual(all_rows["tab_counts"]["resolved"],1)
        Ticket.objects.filter(pk=resolved.pk).update(status="pending")
        reopened=self.client.get(reverse("tickets:list"),{"status":"all"}).data
        self.assertEqual(reopened["count"],3)
        self.assertEqual(reopened["tab_counts"]["resolved"],0)


    def test_admin_and_manager_can_assign_and_unassign(self):
        for role in ("admin", "manager"):
            self.admin.role = role
            self.admin.save()
            self.client.force_login(self.admin)
            self.ticket.refresh_from_db()
            response = self.assignment(self.agent.pk, self.ticket.assignment_version)
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.data["assigned_to"]["name"], "Casey Lane")
            self.assertIsNotNone(response.data["assigned_at"])
            self.assertEqual(self.assignment(None, response.data["assignment_version"]).status_code, 200)

    def test_agent_can_claim_free_ticket_and_release_own(self):
        self.client.force_login(self.agent)
        response = self.assignment(self.agent.pk)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["assigned_to"]["id"], self.agent.pk)
        released = self.assignment(None, 1)
        self.assertEqual(released.status_code, 200)
        self.assertIsNone(released.data["assigned_at"])
        self.assertEqual(released.data["assignment_version"], 2)

    def test_agent_cannot_assign_another_member_or_steal_ticket(self):
        self.client.force_login(self.agent)
        self.assertEqual(self.assignment(self.second.pk).status_code, 403)
        assign_ticket(self.admin, self.ticket.pk, self.second.pk, 0)
        self.assertEqual(self.assignment(self.agent.pk, 1).status_code, 409)
        self.assertEqual(self.assignment(None, 1).status_code, 409)
        self.ticket.refresh_from_db()
        self.assertEqual(self.ticket.assigned_to_id, self.second.pk)

    def test_stale_reassignment_cannot_overwrite_new_owner(self):
        self.assertEqual(self.assignment(self.agent.pk).status_code, 200)
        response = self.assignment(self.second.pk)
        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.data["code"], "assignment_conflict")
        self.assertEqual(self.assignment(self.second.pk, 1).status_code, 200)

    def test_ineligible_and_foreign_members_rejected_without_exposing_details(self):
        other = Organization.objects.create(name="Other", is_active=True)
        foreign = CustomUser.objects.create_user("foreign@example.com", organization=other,
            role="agent", is_active=True, email_verified_at=timezone.now())
        inactive = self.member("inactive@example.com", is_active=False)
        unverified = self.member("unverified@example.com", email_verified_at=None, is_active=False)
        staff = CustomUser.objects.create_user("staff@example.com", account_type="internal", role="", is_staff=True)
        for target in (foreign.pk, inactive.pk, unverified.pk, staff.pk, 999999):
            response = self.assignment(target)
            self.assertEqual(response.status_code, 400)
            self.assertEqual(str(response.data), str(self.assignment(999999).data))
        eligible = self.client.get(reverse("tickets:assignees")).data["results"]
        self.assertEqual({member["id"] for member in eligible}, {self.admin.pk, self.agent.pk, self.second.pk})

    def test_foreign_ticket_and_csrf_are_protected(self):
        other = Organization.objects.create(name="Other", is_active=True)
        self.ticket.organization = other
        self.ticket.save()
        self.assertEqual(self.assignment(self.agent.pk).status_code, 404)
        client = APIClient(enforce_csrf_checks=True)
        client.force_login(self.admin)
        self.assertEqual(client.patch(reverse("tickets:assignment", args=[self.ticket.pk]),
            {"assigned_to": self.agent.pk, "expected_version": 0}, format="json").status_code, 403)

    def test_payload_types_and_extra_fields_rejected(self):
        url = reverse("tickets:assignment", args=[self.ticket.pk])
        for data in ({"assigned_to": True, "expected_version": 0},
            {"assigned_to": self.agent.pk, "expected_version": True},
            {"assigned_to": "1", "expected_version": 0},
            {"assigned_to": None}, {"assigned_to": None, "expected_version": 0, "organization": 1},
            [{"assigned_to": None, "expected_version": 0}]):
            self.assertEqual(self.client.patch(url, data, format="json").status_code, 400)

    def test_ownership_filters_preserve_shared_visibility(self):
        assign_ticket(self.admin, self.ticket.pk, self.agent.pk, 0)
        self.client.force_login(self.agent)
        self.assertEqual(self.client.get(reverse("tickets:list"), {"ownership": "mine"}).data["count"], 1)
        self.assertEqual(self.client.get(reverse("tickets:list"), {"ownership": "unassigned"}).data["count"], 0)
        self.client.force_login(self.second)
        self.assertEqual(self.client.get(reverse("tickets:list"), {"ownership": "mine"}).data["count"], 0)
        self.assertEqual(self.client.get(reverse("tickets:list")).data["count"], 1)
        self.assertEqual(self.client.get(reverse("tickets:detail", args=[self.ticket.pk])).status_code, 200)

    def test_last_reply_is_confirmed_sender_independent_of_assignee(self):
        assign_ticket(self.admin, self.ticket.pk, self.second.pk, 0)
        now = timezone.now()
        TicketMessage.objects.create(ticket=self.ticket, sender_email=self.mailbox.email, body="Answer",
            is_outbound=True, delivery="sent", occurred_at=now, agent=self.agent)
        TicketMessage.objects.create(ticket=self.ticket, sender_email=self.mailbox.email, body="Uncertain",
            is_outbound=True, delivery="uncertain", occurred_at=now + timedelta(seconds=1), agent=self.admin)
        response = self.client.get(reverse("tickets:detail", args=[self.ticket.pk]))
        self.assertEqual(response.data["last_reply"]["agent"]["id"], self.agent.pk)
        self.assertEqual(response.data["assigned_to"]["id"], self.second.pk)
        self.assertEqual(response.data["messages"][0]["agent"]["name"], "Casey Lane")
        TicketMessage.objects.create(ticket=self.ticket, sender_email=self.mailbox.email, body="Gmail answer",
            is_outbound=True, delivery="sent", occurred_at=now + timedelta(seconds=2))
        response = self.client.get(reverse("tickets:detail", args=[self.ticket.pk]))
        self.assertIsNone(response.data["last_reply"]["agent"])

    def test_deactivated_owner_is_visible_but_not_assignable(self):
        assign_ticket(self.admin, self.ticket.pk, self.agent.pk, 0)
        CustomUser.objects.filter(pk=self.agent.pk).update(is_active=False)
        response = self.client.get(reverse("tickets:detail", args=[self.ticket.pk]))
        self.assertFalse(response.data["assigned_to"]["is_active"])
        self.assertEqual(self.assignment(self.second.pk, 1).status_code, 200)


class ConcurrentClaimTests(AssignmentSetup, TransactionTestCase):
    @skipUnlessDBFeature("has_select_for_update")
    def test_only_one_agent_can_claim_the_same_version(self):
        barrier = Barrier(2)
        def claim(pk):
            close_old_connections()
            try:
                actor = CustomUser.objects.get(pk=pk)
                barrier.wait(timeout=10)
                try:
                    assign_ticket(actor, self.ticket.pk, pk, 0)
                    return "assigned"
                except AssignmentConflict:
                    return "conflict"
            finally:
                close_old_connections()
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(claim, [self.agent.pk, self.second.pk]))
        self.assertCountEqual(results, ["assigned", "conflict"])
        self.ticket.refresh_from_db()
        self.assertEqual(self.ticket.assignment_version, 1)
