from datetime import timedelta
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone
from apps.accounts.test_member_management import MemberManagementSetup
from .models import Ticket, GmailMailbox, TicketMessage, EngineeringTicket


class WorkflowTests(MemberManagementSetup, TestCase):
    def setUp(self):
        super().setUp()
        self.now=timezone.now()
        self.mailbox=GmailMailbox.objects.create(organization=self.organization,email="inbox@example.com",connected_by=self.admin,history_id="1",connected_at=self.now)

    def ticket(self, key, outbound=False, engineering=None, status="first_replied", resolved_at=None):
        ticket=Ticket.objects.create(organization=self.organization,mailbox=self.mailbox,gmail_thread_id=key,subject=key,customer_email="customer@example.com",last_message_at=self.now,status=status,assigned_to=self.admin)
        TicketMessage.objects.create(ticket=ticket,sender_email="customer@example.com",body="Message",is_outbound=outbound,delivery="sent" if outbound else "received",occurred_at=self.now)
        if engineering:
            EngineeringTicket.objects.create(support_ticket=ticket,description="Investigate",created_by=self.admin,status=engineering,resolved_at=resolved_at)
        return ticket

    def test_labels_filters_tab_counts_and_analytics_share_workflow(self):
        support=self.ticket("customer sent update")
        customer=self.ticket("support replied",outbound=True)
        engineering=self.ticket("engineering open",outbound=True,engineering="pending")
        ready=self.ticket("engineering result ready",outbound=True,engineering="resolved",resolved_at=self.now+timedelta(seconds=1))
        answered=self.ticket("support relayed result",outbound=True,engineering="resolved",resolved_at=self.now-timedelta(seconds=1))
        self.ticket("closed",status="resolved")
        self.ticket("ignored",status="non_support")
        url=reverse("tickets:list")
        response=self.client.get(url,{"status":"all"}).data
        labels={row["id"]:row["waiting_status"] for row in response["results"]}
        self.assertEqual(labels[engineering.pk],"awaiting_engineering_reply")
        self.assertEqual(labels[ready.pk],"awaiting_support_reply")
        self.assertEqual(labels[answered.pk],"awaiting_customer_reply")
        self.assertEqual(response["tab_counts"]["awaiting"],2)
        self.assertEqual(response["tab_counts"]["awaiting_customer_reply"],2)
        for waiting,ids in [("awaiting_support_reply",{support.pk,ready.pk}),("awaiting_customer_reply",{customer.pk,answered.pk}),("awaiting_engineering_reply",{engineering.pk})]:
            result=self.client.get(url,{"status":waiting}).data
            self.assertEqual({row["id"] for row in result["results"]},ids)
            self.assertEqual(result["count"],len(ids))
        summary=self.client.get(reverse("tickets:company-analytics")).data["summary"]
        self.assertEqual(summary["awaiting_support_reply"],2)
        self.assertEqual(summary["awaiting_customer_reply"],2)
        self.assertEqual(summary["awaiting_engineering_reply"],1)

    def test_engineer_can_view_context_but_cannot_take_support_ownership(self):
        engineer=self.member("workflow-engineer@example.com",role="engineer")
        ticket=self.ticket("Support ownership")
        self.client.force_login(engineer)
        self.assertEqual(self.client.get(reverse("tickets:detail",args=[ticket.pk])).status_code,200)
        self.assertNotIn(engineer.pk,[row["id"] for row in self.client.get(reverse("tickets:assignees")).data["results"]])
        response=self.client.patch(reverse("tickets:assignment",args=[ticket.pk]),{"assigned_to":engineer.pk,"expected_version":0},format="json")
        self.assertEqual(response.status_code,403)

    def test_resolved_engineering_tab_counts_filters_and_reopen(self):
        ready=self.ticket("ready",engineering="resolved",resolved_at=self.now)
        answered=self.ticket("answered",outbound=True,engineering="resolved",resolved_at=self.now)
        self.ticket("pending",engineering="pending")
        self.ticket("ignored resolved",engineering="resolved",status="non_support",resolved_at=self.now)
        url=reverse("tickets:list")
        result=self.client.get(url,{"status":"all","ownership":"engineering_resolved"})
        self.assertEqual(result.status_code,200)
        self.assertEqual(result.data["count"],2)
        self.assertEqual(result.data["tab_counts"]["engineering_resolved"],2)
        self.assertEqual({row["id"] for row in result.data["results"]},{ready.pk,answered.pk})
        closed=self.client.patch(reverse("tickets:detail",args=[answered.pk]),{"status":"resolved"},format="json")
        self.assertEqual(closed.status_code,204)
        result=self.client.get(url,{"status":"all","ownership":"engineering_resolved"}).data
        self.assertEqual(result["tab_counts"]["engineering_resolved"],1)
        self.assertEqual([row["id"] for row in result["results"]],[ready.pk])
        self.assertEqual(result["tab_counts"]["resolved"],1)
        self.assertEqual(EngineeringTicket.objects.get(support_ticket=answered).status,"resolved")
        self.assertEqual(self.client.get(reverse("tickets:company-analytics")).data["summary"]["engineering_resolved"],2)
        EngineeringTicket.objects.filter(support_ticket=ready).update(status="queued",resolved_at=None)
        result=self.client.get(url,{"status":"all","ownership":"engineering_resolved"}).data
        self.assertEqual(result["tab_counts"]["engineering_resolved"],0)
        self.assertEqual(result["results"],[])
        self.assertEqual(self.client.get(reverse("tickets:company-analytics")).data["summary"]["engineering_resolved"],1)

    def test_support_search_ids_text_scope_unread_and_closed_filters(self):
        row=self.ticket("Search investigation")
        row.customer_name="Jamie Parker"
        row.customer_company="Acme Tools"
        row.save()
        for text in ["Unique stacktrace", "Unique stacktrace twice"]:
            TicketMessage.objects.create(ticket=row,sender_email=row.customer_email,body=text,occurred_at=self.now)
        self.ticket("Unrelated")
        closed=self.ticket("Closed investigation",status="resolved")
        url=reverse("tickets:list")
        for term in [str(row.pk),f"#{row.pk}",f"Ticket #{row.pk}","Jamie Parker","Acme Tools","Unique stacktrace"]:
            response=self.client.get(url,{"status":"all","q":term}).data
            self.assertEqual(response["count"],1,term)
            self.assertEqual([item["id"] for item in response["results"]],[row.pk])
        self.assertEqual(self.client.get(url,{"status":"all","q":f"#{closed.pk}"}).data["count"],0)
        self.assertEqual(self.client.get(url,{"status":"resolved","q":f"#{closed.pk}"}).data["count"],1)
        self.assertEqual(self.client.get(url,{"status":"all","q":"#999999999999999999999999"}).data["count"],0)
        latest=row.messages.latest("pk")
        self.client.post(reverse("tickets:support-read",args=[row.pk]),{"message_id":latest.pk},format="json")
        response=self.client.get(url,{"status":"all","q":str(row.pk),"unread":"1"}).data
        self.assertEqual(response["count"],0)
        self.assertEqual(response["unread_count"],1)
        from apps.organizations.models import Organization
        row.organization=Organization.objects.create(name="Search outsider",is_active=True)
        row.save()
        self.assertEqual(self.client.get(url,{"status":"all","q":"Unique stacktrace"}).data["count"],0)
