from datetime import datetime, timezone as dt_timezone
from importlib import import_module
from types import SimpleNamespace

from django.apps import apps
from django.db import connection
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from apps.organizations.models import Organization
from .assignment import assign_ticket
from .models import Ticket, TicketAssignmentEvent, TicketMessage, TicketResolution
from .test_assignment import AssignmentSetup


class MemberActivityTests(AssignmentSetup, TestCase):
    def event(self, when, member=None, version=1):
        return TicketAssignmentEvent.objects.create(ticket=self.ticket, assigned_to=member or self.agent,
            assigned_by=self.admin, assigned_at=when, version=version)

    def activity(self, member=None, **params):
        return self.client.get(reverse('tickets:member-activity', args=[(member or self.agent).pk]),
            {'week': '2026-11-18', **params})

    def test_assignment_and_release_record_history_but_noop_does_not(self):
        assign_ticket(self.admin, self.ticket.pk, self.agent.pk, 0)
        assign_ticket(self.admin, self.ticket.pk, self.agent.pk, 1)
        assign_ticket(self.admin, self.ticket.pk, None, 1)
        self.assertEqual(TicketAssignmentEvent.objects.count(), 2)
        first, last = TicketAssignmentEvent.objects.order_by('pk')
        self.assertEqual(first.assigned_to_id, self.agent.pk)
        self.assertEqual(first.assigned_by_id, self.admin.pk)
        self.assertIsNone(last.assigned_to_id)

    def test_weekly_counts_deduplicate_tickets_and_preserve_transfers(self):
        self.event(datetime(2026, 11, 16, 12, tzinfo=dt_timezone.utc), version=1)
        self.event(datetime(2026, 11, 21, 12, tzinfo=dt_timezone.utc), version=2)
        self.event(datetime(2026, 11, 22, 12, tzinfo=dt_timezone.utc), self.second, 3)
        data = self.activity().data
        self.assertEqual(str(data['week_start']), '2026-11-16')
        self.assertEqual(str(data['week_end']), '2026-11-22')
        self.assertEqual(data['summary']['assigned_week'], 1)
        self.assertEqual(data['summary']['weekend_assignments'], 1)
        self.assertEqual(data['tickets']['count'], 1)
        self.assertEqual([row['assigned'] for row in data['daily']], [1, 0, 0, 0, 0, 1, 0])
        self.assertEqual(self.activity(self.second).data['summary']['assigned_week'], 1)

    def test_weekend_uses_local_assignment_date_and_week_excludes_next_monday(self):
        self.organization.timezone = 'Asia/Tehran'
        self.organization.save()
        self.event(datetime(2026, 11, 20, 20, 30, tzinfo=dt_timezone.utc), version=1)  # Saturday locally.
        self.event(datetime(2026, 11, 22, 20, 30, tzinfo=dt_timezone.utc), version=2)  # Next Monday locally.
        data = self.activity().data
        self.assertEqual(data['summary']['weekend_assignments'], 1)
        self.assertEqual([row['assigned'] for row in data['daily']], [0, 0, 0, 0, 0, 1, 0])
        self.assertEqual(self.activity(kind='weekend_assignments').data['tickets']['count'], 1)

    def test_pending_is_current_queue_independent_of_selected_week(self):
        assign_ticket(self.admin, self.ticket.pk, self.agent.pk, 0)
        data = self.activity(week='2020-01-01', kind='pending').data
        self.assertEqual(data['summary']['pending'], 1)
        self.assertEqual(data['summary']['assigned_week'], 0)
        self.assertEqual(data['tickets']['count'], 1)
        Ticket.objects.filter(pk=self.ticket.pk).update(status='first_replied')
        self.assertEqual(self.activity().data['summary']['pending'], 0)

    def test_resolutions_and_daily_activity_preserve_history(self):
        for when in (datetime(2026, 11, 16, 12, tzinfo=dt_timezone.utc), datetime(2026, 11, 17, 12, tzinfo=dt_timezone.utc)):
            TicketResolution.objects.create(ticket=self.ticket, resolved_by=self.agent, resolved_at=when)
        data = self.activity(kind='resolved_week').data
        self.assertEqual(data['summary']['resolved_week'], 1)
        self.assertEqual(data['tickets']['count'], 1)
        self.assertEqual([row['resolved'] for row in data['daily']], [1, 1, 0, 0, 0, 0, 0])

    def test_team_weekly_counts_and_weekend_incoming_use_first_received_message(self):
        when = datetime(2026, 11, 21, 12, tzinfo=dt_timezone.utc)
        self.event(when)
        TicketMessage.objects.create(ticket=self.ticket, sender_email='customer@example.com', body='Hello', occurred_at=when)
        response = self.client.get(reverse('tickets:analytics'), {'week': '2026-11-16'})
        self.assertEqual(response.data['week']['weekend_incoming'], 1)
        self.assertEqual(response.data['week']['assigned_tickets'], 1)
        row = next(row for row in response.data['results'] if row['id'] == self.agent.pk)
        self.assertEqual(row['assigned_week'], 1)
        self.assertEqual(row['weekend_assignments'], 1)
        TicketMessage.objects.create(ticket=self.ticket, sender_email='customer@example.com', body='Earlier',
            occurred_at=datetime(2026, 11, 20, 12, tzinfo=dt_timezone.utc))
        response = self.client.get(reverse('tickets:analytics'), {'week': '2026-11-16'})
        self.assertEqual(response.data['week']['weekend_incoming'], 0)

    def test_page_and_api_are_organization_scoped_and_require_authentication(self):
        other = Organization.objects.create(name='Other', is_active=True)
        foreign = type(self.agent).objects.create_user('foreign@example.com', organization=other,
            role='agent', is_active=True, email_verified_at=timezone.now())
        self.assertEqual(self.activity(foreign).status_code, 404)
        self.assertEqual(self.client.get(reverse('ticket-activity', args=[foreign.pk])).status_code, 404)
        self.assertEqual(self.client.get(reverse('ticket-activity', args=[self.agent.pk])).status_code, 200)
        self.client.force_login(self.agent)
        self.assertEqual(self.activity().status_code, 200)
        self.client.logout()
        self.assertEqual(self.activity().status_code, 403)
        self.assertEqual(self.client.get(reverse('ticket-activity', args=[self.agent.pk])).status_code, 302)

    def test_invalid_week_and_category_are_rejected(self):
        for week in ('bad', '9999-12-31', '0001-01-01'):
            # The first Monday is valid and must not overflow.
            expected = 200 if week == '0001-01-01' else 400
            self.assertEqual(self.activity(week=week).status_code, expected)
        self.assertEqual(self.activity(kind='bad').status_code, 400)

    def test_migration_snapshots_only_known_current_assignments_once(self):
        when = datetime(2026, 11, 20, 12, tzinfo=dt_timezone.utc)
        Ticket.objects.filter(pk=self.ticket.pk).update(assigned_to=self.agent, assigned_at=when, assignment_version=4)
        snapshot = import_module('apps.tickets.migrations.0004_ticketassignmentevent').snapshot_assignments
        snapshot(apps, SimpleNamespace(connection=connection))
        snapshot(apps, SimpleNamespace(connection=connection))
        event = TicketAssignmentEvent.objects.get()
        self.assertTrue(event.is_snapshot)
        self.assertIsNone(event.assigned_by_id)
        self.assertEqual(event.assigned_at, when)
        self.assertEqual(event.version, 4)
