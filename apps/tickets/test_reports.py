from datetime import datetime, timedelta, timezone as dt_timezone

from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from apps.organizations.models import Organization
from .models import Ticket, TicketAssignmentEvent, TicketMessage, TicketResolution
from .test_assignment import AssignmentSetup


class CompanyAndPeriodTests(AssignmentSetup, TestCase):
    def company(self, **params):
        return self.client.get(reverse('tickets:company-analytics'), params)

    def activity(self, **params):
        return self.client.get(reverse('tickets:member-activity', args=[self.agent.pk]), params)

    def event(self, when, version=1):
        return TicketAssignmentEvent.objects.create(ticket=self.ticket, assigned_to=self.agent,
            assigned_by=self.admin, assigned_at=when, version=version)

    def test_company_lifetime_counts_ignore_date_filters_and_deduplicate_resolution_credit(self):
        old = datetime(2020, 1, 1, tzinfo=dt_timezone.utc)
        self.event(old)
        for when in (old, timezone.now()):
            TicketResolution.objects.create(ticket=self.ticket, resolved_by=self.agent, resolved_at=when)
        data = self.company(**{'from': '2026-11-01', 'to': '2026-11-20'}).data
        self.assertEqual(data['scope'], 'all_time')
        self.assertEqual(data['summary']['total'], 1)
        self.assertEqual(data['summary']['pending'], 1)
        self.assertEqual(data['summary']['resolved'], 0)
        self.assertEqual(data['summary']['reopened'], 1)
        row = next(row for row in data['results'] if row['id'] == self.agent.pk)
        self.assertEqual(row['resolved_total'], 1)
        self.assertEqual(row['assigned_total'], 1)
        self.assertNotIn('pending', row)
        self.assertNotIn('last_resolved_at', row)
        self.assertEqual(len(data['monthly']), 12)

    def test_company_average_response_uses_first_received_time_and_mailbox_status_counts(self):
        when = timezone.now() - timedelta(hours=2)
        TicketMessage.objects.create(ticket=self.ticket, sender_email='customer@example.com', body='Question', occurred_at=when)
        Ticket.objects.filter(pk=self.ticket.pk).update(first_replied_at=when + timedelta(minutes=30), status='resolved')
        data = self.company().data
        self.assertEqual(data['summary']['average_first_response_seconds'], 1800)
        self.assertEqual(data['summary']['resolved_rate'], 100)
        self.assertEqual(data['summary']['unattributed_resolved'], 1)
        self.assertEqual(data['mailboxes'][0]['total'], 1)
        self.assertEqual(data['mailboxes'][0]['resolved'], 1)

    def test_company_endpoint_is_scoped_and_handles_empty_averages(self):
        other = Organization.objects.create(name='Other', is_active=True)
        Ticket.objects.create(organization=other, mailbox=self.mailbox, subject='Other', gmail_thread_id='foreign',
            customer_email='foreign@example.com', last_message_at=timezone.now())
        data = self.company().data
        self.assertEqual(data['summary']['total'], 1)
        self.assertIsNone(data['summary']['average_first_response_seconds'])
        self.client.logout()
        self.assertEqual(self.company().status_code, 403)

    def test_calendar_october_boundaries_and_daily_buckets(self):
        for index, when in enumerate((datetime(2025, 9, 30, 23, 59, tzinfo=dt_timezone.utc),
            datetime(2025, 10, 1, tzinfo=dt_timezone.utc), datetime(2025, 11, 1, tzinfo=dt_timezone.utc)), 1):
            self.event(when, index)
        data = self.activity(preset='month', year=2025, month=10).data
        self.assertEqual(str(data['from']), '2025-10-01')
        self.assertEqual(str(data['to']), '2025-10-31')
        self.assertEqual(len(data['daily']), 31)
        self.assertEqual(data['summary']['assigned_week'], 1)
        self.assertEqual(sum(row['assigned'] for row in data['daily']), 1)

    def test_leap_year_and_monthly_timezone_buckets(self):
        self.organization.timezone = 'Asia/Tehran'
        self.organization.save()
        self.event(datetime(2024, 2, 29, 20, 30, tzinfo=dt_timezone.utc))  # March locally.
        data = self.activity(preset='year', year=2024).data
        self.assertEqual(str(data['from']), '2024-01-01')
        self.assertEqual(str(data['to']), '2024-12-31')
        self.assertEqual(data['bucket'], 'month')
        self.assertEqual(len(data['daily']), 12)
        self.assertEqual(data['daily'][2]['assigned'], 1)
        self.assertEqual(data['daily'][1]['assigned'], 0)

    def test_custom_period_filters_history_without_changing_current_pending_queue(self):
        Ticket.objects.filter(pk=self.ticket.pk).update(assigned_to=self.agent)
        self.event(datetime(2020, 1, 10, tzinfo=dt_timezone.utc))
        data = self.activity(preset='custom', **{'from': '2020-01-01', 'to': '2020-01-31'}).data
        self.assertEqual(data['summary']['assigned_week'], 1)
        self.assertEqual(data['summary']['pending'], 1)
        self.assertEqual(data['tickets']['count'], 1)
        self.assertEqual(self.activity(preset='month', year=2020, month=2).data['summary']['assigned_week'], 0)

    def test_invalid_presets_and_ranges_are_rejected(self):
        for params in ({'preset': 'bad'}, {'preset': 'month', 'month': 13}, {'preset': 'year', 'year': 'bad'},
            {'preset': 'custom', 'from': '2026-11-20', 'to': '2026-01-01'},
            {'preset': 'custom', 'from': '2020-01-01', 'to': '2026-01-01'}):
            self.assertEqual(self.activity(**params).status_code, 400)
