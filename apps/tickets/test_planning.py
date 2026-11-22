from datetime import timedelta
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone
from uuid import uuid4
from apps.accounts.test_member_management import MemberManagementSetup
from apps.organizations.models import Organization
from .models import EngineeringTicket, EngineeringReadReceipt, SupportReadReceipt, EngineeringNotification, TicketMessage, Ticket, GmailMailbox


class PlanningTests(MemberManagementSetup, TestCase):
    def setUp(self):
        super().setUp()
        self.engineer=self.member("planning-engineer@example.com",role="engineer",first_name="Sam")
        self.teammate=self.member("planning-teammate@example.com",role="engineer",first_name="Taylor")
        mailbox=GmailMailbox.objects.create(organization=self.organization,email="plan@example.com",connected_by=self.admin,connected_at=timezone.now(),history_id="1")
        self.support=Ticket.objects.create(organization=self.organization,mailbox=mailbox,gmail_thread_id="plan",subject="Planning issue",customer_email="customer@example.com",last_message_at=timezone.now())
        self.message=TicketMessage.objects.create(ticket=self.support,body="Please check",sender_email="customer@example.com",occurred_at=timezone.now())
        self.ticket=EngineeringTicket.objects.create(support_ticket=self.support,description="Issue",created_by=self.admin)
        self.url=reverse("tickets:engineering-detail",args=[self.ticket.pk])

    def test_triage_queue_start_due_priority_resolve_and_reopen(self):
        self.client.force_login(self.engineer)
        due=(timezone.localdate()-timedelta(days=1)).isoformat()
        response=self.client.patch(self.url,{"status":"queued","priority":"urgent","due_date":due,"queue_position":1},format="json")
        self.assertEqual(response.status_code,200)
        self.assertEqual(response.data["status"],"queued")
        self.assertTrue(response.data["is_overdue"])
        response=self.client.patch(self.url,{"status":"in_progress"},format="json")
        self.assertEqual(response.status_code,200)
        self.assertEqual(response.data["assigned_to"]["id"],self.engineer.pk)
        response=self.client.patch(self.url,{"status":"resolved","result":"Fixed"},format="json")
        self.assertEqual(response.status_code,200)
        self.assertFalse(response.data["is_overdue"])
        response=self.client.patch(self.url,{"status":"pending"},format="json")
        self.assertEqual(response.status_code,200)
        self.assertIsNone(response.data["resolved_at"])
        self.assertEqual(response.data["result"],"Fixed")
        self.assertEqual(EngineeringNotification.objects.filter(kind="result",read_at__isnull=True).count(),0)
        self.assertGreaterEqual(len(response.data["activity"]),4)
        self.client.force_login(self.teammate)
        self.assertEqual(self.client.patch(self.url,{"priority":"low"},format="json").status_code,403)

    def test_engineering_reads_are_per_user_and_revision_safe(self):
        self.client.force_login(self.engineer)
        self.assertTrue(self.client.get(self.url).data["is_unread"])
        self.assertFalse(EngineeringReadReceipt.objects.exists())
        url=reverse("tickets:engineering-read",args=[self.ticket.pk])
        response=self.client.post(url,{"revision":1},format="json")
        self.assertEqual(response.status_code,200)
        self.assertFalse(response.data["is_unread"])
        self.assertEqual(response.data["read_by"][0]["name"],"Sam")
        self.client.force_login(self.teammate)
        self.assertTrue(self.client.get(self.url).data["is_unread"])
        comment_url=reverse("tickets:engineering-comments",args=[self.ticket.pk])
        self.assertEqual(self.client.post(comment_url,{"body":"New evidence","request_id":str(uuid4())},format="json").status_code,201)
        self.client.force_login(self.engineer)
        response=self.client.post(url,{"revision":1},format="json")
        self.assertTrue(response.data["is_unread"])
        self.assertEqual(self.client.post(url,{"revision":2},format="json").data["is_unread"],False)
        self.assertTrue(self.client.post(url,{"read":False},format="json").data["is_unread"])

    def test_support_message_receipts_and_tenant_isolation(self):
        self.client.force_login(self.engineer)
        detail=reverse("tickets:detail",args=[self.support.pk])
        self.assertTrue(self.client.get(detail).data["is_unread"])
        url=reverse("tickets:support-read",args=[self.support.pk])
        self.assertEqual(self.client.post(url,{"message_id":self.message.pk},format="json").status_code,200)
        self.assertFalse(self.client.get(detail).data["is_unread"])
        latest=TicketMessage.objects.create(ticket=self.support,body="Update",sender_email="customer@example.com",occurred_at=timezone.now())
        self.assertTrue(self.client.get(detail).data["is_unread"])
        self.client.post(url,{"message_id":self.message.pk},format="json")
        self.assertTrue(self.client.get(detail).data["is_unread"])
        other=Organization.objects.create(name="Other",is_active=True)
        self.support.organization=other
        self.support.save()
        self.assertEqual(self.client.post(url,{"message_id":latest.pk},format="json").status_code,404)
        self.assertEqual(self.client.post(reverse("tickets:engineering-read",args=[self.ticket.pk]),{"revision":1},format="json").status_code,404)

    def test_board_order_workload_and_scoped_filters(self):
        self.client.force_login(self.engineer)
        self.client.post(reverse("tickets:engineering-read",args=[self.ticket.pk]),{"revision":1},format="json")
        self.client.patch(self.url,{"status":"in_progress","priority":"urgent"},format="json")
        board=self.client.get(reverse("tickets:engineering-board")).data
        active=next(column for column in board["columns"] if column["status"]=="in_progress")
        self.assertEqual(active["results"][0]["id"],self.ticket.pk)
        workload=self.client.get(reverse("tickets:engineering-workload")).data
        row=next(member for member in workload["results"] if member["id"]==self.engineer.pk)
        self.assertEqual(row["in_progress"],1)
        self.assertEqual(row["working_on"][0]["id"],self.ticket.pk)
        result=self.client.get(reverse("tickets:engineering-list"),{"status":"all","assignee":self.teammate.pk})
        self.assertEqual(result.data["count"],0)
        self.assertEqual(self.client.get(reverse("tickets:engineering-list"),{"status":"all","unread":"1"}).data["count"],0)
        self.client.force_login(self.teammate)
        self.assertEqual(self.client.get(reverse("tickets:engineering-list"),{"status":"all","unread":"1"}).data["count"],1)

    def test_invalid_planning_values_and_stale_edits(self):
        timestamp=self.client.get(self.url).data["updated_at"]
        self.client.patch(self.url,{"priority":"high"},format="json")
        self.assertEqual(self.client.patch(self.url,{"priority":"low","expected_updated_at":timestamp},format="json").status_code,409)
        for values in ({"priority":"invalid"},{"due_date":"not a date"},{"queue_position":0}):
            self.assertEqual(self.client.patch(self.url,values,format="json").status_code,400)

    def test_board_triage_does_not_falsely_mark_content_read(self):
        self.client.force_login(self.engineer)
        response=self.client.patch(self.url,{"status":"queued"},format="json")
        self.assertEqual(response.status_code,200)
        self.assertTrue(response.data["is_unread"])
        self.assertFalse(EngineeringReadReceipt.objects.filter(ticket=self.ticket,user=self.engineer).exists())

    def test_all_board_members_can_move_and_self_assign_with_audit(self):
        agent=self.member("board-support@example.com",first_name="Casey")
        self.ticket.assigned_to=self.engineer
        self.ticket.save()
        self.client.force_login(agent)
        response=self.client.patch(self.url,{"status":"queued"},format="json")
        self.assertEqual(response.status_code,200)
        self.assertEqual(response.data["assigned_to"]["id"],self.engineer.pk)
        response=self.client.patch(self.url,{"assigned_to":agent.pk},format="json")
        self.assertEqual(response.status_code,200)
        self.assertEqual(response.data["assigned_to"]["id"],agent.pk)
        event=response.data["activity"][0]
        self.assertEqual(event["actor"]["name"],"Casey")
        self.assertEqual(event["changes"]["assigned_to"]["from_name"],"Sam")
        self.assertEqual(event["changes"]["assigned_to"]["to_name"],"Casey")
        self.assertEqual(self.client.patch(self.url,{"assigned_to":self.teammate.pk},format="json").status_code,403)
        self.assertEqual(self.client.patch(self.url,{"status":"in_progress"},format="json").status_code,200)

    def test_labels_colors_tenant_scope_and_history(self):
        from .models import EngineeringLabel
        agent=self.member("labels-support@example.com")
        self.client.force_login(agent)
        labels=reverse("tickets:engineering-labels")
        response=self.client.post(labels,{"name":"Bug","color":"#facc15"},format="json")
        self.assertEqual(response.status_code,201)
        label_id=response.data["id"]
        select=reverse("tickets:engineering-ticket-labels",args=[self.ticket.pk])
        self.assertEqual(self.client.post(select,{"label_id":label_id,"selected":True},format="json").status_code,200)
        detail=self.client.get(self.url).data
        self.assertEqual(detail["labels"][0]["name"],"Bug")
        self.assertEqual(detail["activity"][0]["actor"]["id"],agent.pk)
        response=self.client.patch(reverse("tickets:engineering-label",args=[label_id]),{"name":"Product bug","color":"#2563eb"},format="json")
        self.assertEqual(response.status_code,200)
        self.assertEqual(self.client.get(self.url).data["labels"][0]["color"],"#2563eb")
        self.assertEqual(self.client.post(labels,{"name":"product BUG","color":"#000000"},format="json").status_code,400)
        self.assertEqual(self.client.post(labels,{"name":"Unsafe","color":"url(evil)"},format="json").status_code,400)
        other=Organization.objects.create(name="Label tenant",is_active=True)
        foreign=EngineeringLabel.objects.create(organization=other,name="Foreign",color="#000000",created_by=agent)
        self.assertEqual(self.client.post(select,{"label_id":foreign.pk,"selected":True},format="json").status_code,404)
        self.assertEqual(self.client.patch(reverse("tickets:engineering-label",args=[foreign.pk]),{"name":"Oops","color":"#ffffff"},format="json").status_code,404)
        self.assertEqual(self.client.get(labels).data["results"],[{"id":label_id,"name":"Product bug","color":"#2563eb"}])

    def test_board_paginates_columns_without_a_list_view(self):
        sources=Ticket.objects.bulk_create([Ticket(organization=self.organization,mailbox=self.support.mailbox,gmail_thread_id=f"extra-{index}",subject=f"Issue {index}",customer_email="customer@example.com",last_message_at=timezone.now()) for index in range(30)])
        EngineeringTicket.objects.bulk_create([EngineeringTicket(support_ticket=source,description="Issue",created_by=self.admin) for source in sources])
        url=reverse("tickets:engineering-board")
        first=next(column for column in self.client.get(url).data["columns"] if column["status"]=="pending")
        second=self.client.get(url,{"column":"pending","page":2}).data["columns"][0]
        self.assertEqual(first["count"],31)
        self.assertTrue(first["has_more"])
        self.assertEqual(len(first["results"]),25)
        self.assertEqual(len(second["results"]),6)
        self.assertFalse(second["has_more"])
        self.assertFalse({row["id"] for row in first["results"]}&{row["id"] for row in second["results"]})

    def test_search_engineering_and_support_ids_keywords_and_scope(self):
        from .models import EngineeringComment
        new_id=self.support.pk+1000
        EngineeringTicket.objects.filter(pk=self.ticket.pk).update(id=new_id)
        self.ticket.pk=new_id
        self.assertNotEqual(self.ticket.pk,self.support.pk)
        self.ticket.result="Export encoding workaround"
        self.ticket.save()
        EngineeringComment.objects.create(engineering_ticket=self.ticket,author=self.admin,body="Unique investigation note")
        EngineeringComment.objects.create(engineering_ticket=self.ticket,author=self.admin,body="Unique investigation note again")
        url=reverse("tickets:engineering-list")
        for term in [f"Ticket #{self.support.pk}",f"ticket {self.support.pk}",f"#{self.support.pk}",str(self.support.pk),"encoding","Unique investigation"]:
            result=self.client.get(url,{"status":"all","q":term})
            self.assertEqual(result.status_code,200,term)
            self.assertEqual([row["id"] for row in result.data["results"]],[self.ticket.pk],term)
            board=self.client.get(reverse("tickets:engineering-board"),{"q":term}).data
            self.assertEqual(sum(column["count"] for column in board["columns"]),1,term)
        for term in [str(self.ticket.pk), "#999999999999999999999999999", "#9999999", "no such keyword"]:
            self.assertEqual(self.client.get(url,{"status":"all","q":term}).data["count"],0)
        self.support.organization=Organization.objects.create(name="Other search",is_active=True)
        self.support.save(update_fields=["organization"])
        self.assertEqual(self.client.get(url,{"status":"all","q":f"#{self.support.pk}"}).data["count"],0)
