import uuid
from django.utils import timezone

from django.conf import settings
from django.db import models
from django.db.models.functions import Lower


class GmailMailbox(models.Model):
    organization = models.ForeignKey("organizations.Organization", on_delete=models.PROTECT)
    email = models.EmailField()
    encrypted_credentials = models.TextField(editable=False)
    is_active = models.BooleanField(default=True)
    history_id = models.CharField(max_length=100)
    connected_at = models.DateTimeField()
    last_synced_at = models.DateTimeField(null=True, blank=True)
    sync_error = models.CharField(max_length=40, blank=True)
    last_attempt_at = models.DateTimeField(null=True, blank=True)
    next_retry_at = models.DateTimeField(null=True, blank=True)
    consecutive_failures = models.PositiveIntegerField(default=0)
    last_reconciled_at = models.DateTimeField(null=True, blank=True)
    connection_version = models.PositiveBigIntegerField(default=1, editable=False)
    connected_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)

    class Meta:
        constraints = [models.UniqueConstraint(Lower("email"), name="tickets_mailbox_email_ci_unique")]


class GmailImportIssue(models.Model):
    """Durable reference to an unparsed message; no message body or credentials."""
    mailbox = models.ForeignKey(GmailMailbox, on_delete=models.PROTECT, related_name="import_issues")
    gmail_message_id = models.CharField(max_length=200)
    error_code = models.CharField(max_length=40, default="invalid_message")
    attempts = models.PositiveIntegerField(default=1)
    created_at = models.DateTimeField(auto_now_add=True)
    next_retry_at = models.DateTimeField()

    class Meta:
        constraints = [models.UniqueConstraint(fields=["mailbox", "gmail_message_id"], name="tickets_unique_import_issue")]


class Ticket(models.Model):
    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        FIRST_REPLIED = "first_replied", "First replied"
        RESOLVED = "resolved", "Resolved"
        NON_SUPPORT = "non_support", "Non-support"

    organization = models.ForeignKey("organizations.Organization", on_delete=models.PROTECT)
    mailbox = models.ForeignKey(GmailMailbox, on_delete=models.PROTECT, related_name="tickets")
    gmail_thread_id = models.CharField(max_length=200)
    subject = models.CharField(max_length=998)
    customer_email = models.EmailField()
    customer_name = models.CharField(max_length=200, blank=True)
    customer_company = models.CharField(max_length=200, blank=True)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PENDING)
    created_at = models.DateTimeField(auto_now_add=True)
    last_message_at = models.DateTimeField()
    first_replied_at = models.DateTimeField(null=True, blank=True)
    resolved_at = models.DateTimeField(null=True, blank=True)
    assigned_to = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT,
        null=True, blank=True, related_name="assigned_tickets")
    assigned_at = models.DateTimeField(null=True, blank=True)
    assignment_version = models.PositiveBigIntegerField(default=0, editable=False)
    non_support_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT,
        null=True, blank=True, related_name="non_support_tickets")
    non_support_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["mailbox", "gmail_thread_id"], name="tickets_unique_mailbox_thread"),
            models.CheckConstraint(condition=models.Q(status__in=["pending", "first_replied", "resolved", "non_support"]), name="tickets_valid_status"),
        ]
        indexes = [models.Index(fields=["organization", "status", "-last_message_at"], name="tickets_org_status_time")]


class TicketAssignmentEvent(models.Model):
    ticket = models.ForeignKey(Ticket, on_delete=models.PROTECT, related_name="assignment_events")
    assigned_to = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT,
        null=True, blank=True, related_name="ticket_assignment_events")
    assigned_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT,
        null=True, blank=True, related_name="ticket_assignment_actions")
    assigned_at = models.DateTimeField(default=timezone.now, db_index=True)
    version = models.PositiveBigIntegerField()
    is_snapshot = models.BooleanField(default=False, editable=False)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["ticket", "version"], name="tickets_assignment_event_version")]
        indexes = [models.Index(fields=["assigned_to", "assigned_at"], name="tickets_assignee_event_time")]


class TicketResolution(models.Model):
    """One recorded transition to resolved; reopening preserves historical credit."""
    ticket = models.ForeignKey(Ticket, on_delete=models.PROTECT, related_name="resolutions")
    resolved_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT,
        related_name="ticket_resolutions")
    resolved_at = models.DateTimeField(default=timezone.now, editable=False, db_index=True)

    class Meta:
        indexes = [models.Index(fields=["resolved_by", "resolved_at"], name="tickets_resolver_time")]


class TicketMessage(models.Model):
    class Delivery(models.TextChoices):
        RECEIVED = "received", "Received"
        SENDING = "sending", "Sending"
        SENT = "sent", "Sent"
        UNCERTAIN = "uncertain", "Delivery uncertain"

    ticket = models.ForeignKey(Ticket, on_delete=models.PROTECT, related_name="messages")
    gmail_message_id = models.CharField(max_length=200, null=True, blank=True)
    message_id = models.CharField(max_length=998, blank=True)
    in_reply_to = models.CharField(max_length=998, blank=True)
    sender_email = models.EmailField()
    body = models.TextField()
    has_attachments = models.BooleanField(default=False)
    body_truncated = models.BooleanField(default=False)
    is_outbound = models.BooleanField(default=False)
    delivery = models.CharField(max_length=20, choices=Delivery.choices, default=Delivery.RECEIVED)
    occurred_at = models.DateTimeField()
    agent = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True)
    request_id = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["ticket", "gmail_message_id"], condition=models.Q(gmail_message_id__isnull=False), name="tickets_unique_remote_message"),
            models.CheckConstraint(condition=models.Q(delivery__in=["received", "sending", "sent", "uncertain"]), name="tickets_valid_delivery"),
        ]
        ordering = ["occurred_at", "pk"]


class EngineeringTicket(models.Model):
    support_ticket = models.ForeignKey(Ticket, on_delete=models.PROTECT, related_name="engineering_tickets")
    description = models.TextField()
    description_doc = models.JSONField(default=dict, blank=True)
    result_doc = models.JSONField(default=dict, blank=True)
    linked_urls = models.JSONField(default=list, blank=True)
    status = models.CharField(max_length=20, default="pending", choices=[("pending", "Pending"), ("queued", "Queued"), ("in_progress", "In progress"), ("resolved", "Resolved")])
    priority = models.CharField(max_length=10, default="normal", choices=[("low", "Low"), ("normal", "Normal"), ("high", "High"), ("urgent", "Urgent")])
    due_date = models.DateField(null=True, blank=True)
    queue_position = models.PositiveIntegerField(default=1000)
    labels = models.ManyToManyField("EngineeringLabel", related_name="tickets", blank=True)
    revision = models.PositiveBigIntegerField(default=1)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="engineering_referrals")
    assigned_to = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True, related_name="engineering_tickets")
    result = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    resolved_at = models.DateTimeField(null=True, blank=True)
    resolved_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True, related_name="engineering_resolutions")

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["support_ticket"], name="engineering_one_referral"),
            models.CheckConstraint(condition=models.Q(status__in=["pending", "queued", "in_progress", "resolved"]), name="engineering_valid_status"),
        ]
        ordering = ["-updated_at", "-pk"]


class EngineeringNotification(models.Model):
    kind = models.CharField(max_length=20, default="result", choices=[("result", "Result"), ("mention", "Mention")])
    comment = models.ForeignKey("EngineeringComment", on_delete=models.CASCADE, null=True, blank=True)
    recipient = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    engineering_ticket = models.ForeignKey(EngineeringTicket, on_delete=models.CASCADE)
    created_at = models.DateTimeField(auto_now_add=True)
    read_at = models.DateTimeField(null=True, blank=True)


class SupportDraft(models.Model):
    source_message = models.OneToOneField(TicketMessage, on_delete=models.CASCADE, related_name="support_draft")
    body = models.TextField(blank=True)
    generating_until = models.DateTimeField(null=True, blank=True)
    updated_at = models.DateTimeField(auto_now=True)


class EngineeringUpdate(models.Model):
    engineering_ticket = models.ForeignKey(EngineeringTicket, on_delete=models.CASCADE, related_name="updates")
    author = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    body = models.TextField()
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ["created_at", "pk"]


class TicketScreenshot(models.Model):
    ticket = models.ForeignKey(Ticket, on_delete=models.CASCADE, related_name="screenshots")
    message = models.ForeignKey(TicketMessage, on_delete=models.CASCADE, null=True, blank=True)
    uploaded_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True)
    filename = models.CharField(max_length=200)
    mime_type = models.CharField(max_length=40)
    remote_attachment_id = models.CharField(max_length=500, blank=True)
    content = models.BinaryField(default=bytes, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["message", "remote_attachment_id"], condition=~models.Q(remote_attachment_id=""), name="tickets_unique_screenshot")]


class EngineeringComment(models.Model):
    engineering_ticket = models.ForeignKey(EngineeringTicket, on_delete=models.CASCADE, related_name="comments")
    author = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    body = models.TextField()
    mentions = models.ManyToManyField(settings.AUTH_USER_MODEL, related_name="engineering_mentions", blank=True)
    request_id = models.UUIDField(unique=True, default=uuid.uuid4)
    version = models.PositiveIntegerField(default=1)
    created_at = models.DateTimeField(auto_now_add=True)
    edited_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["created_at", "pk"]


class EngineeringCommentImage(models.Model):
    comment = models.ForeignKey(EngineeringComment, on_delete=models.CASCADE, related_name="images")
    filename = models.CharField(max_length=200)
    mime_type = models.CharField(max_length=40)
    content = models.BinaryField()


class AIQuota(models.Model):
    organization = models.OneToOneField("organizations.Organization", on_delete=models.CASCADE)
    daily_limit = models.PositiveIntegerField(default=100)


class AIUsageDay(models.Model):
    organization = models.ForeignKey("organizations.Organization", on_delete=models.CASCADE)
    day = models.DateField()
    requests = models.PositiveIntegerField(default=0)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["organization", "day"], name="tickets_ai_org_day")]


class AIRequestLog(models.Model):
    usage_day = models.ForeignKey(AIUsageDay, on_delete=models.CASCADE, related_name="calls")
    ticket = models.ForeignKey(Ticket, on_delete=models.SET_NULL, null=True)
    requested_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True)
    purpose = models.CharField(max_length=30)
    provider = models.CharField(max_length=20)
    model = models.CharField(max_length=120)
    status = models.CharField(max_length=20, default="running")
    error_code = models.CharField(max_length=40, blank=True)
    input_tokens = models.PositiveIntegerField(default=0)
    output_tokens = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)


class EngineeringReadReceipt(models.Model):
    ticket = models.ForeignKey(EngineeringTicket, on_delete=models.CASCADE, related_name="read_receipts")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    revision = models.PositiveBigIntegerField(default=0)
    read_at = models.DateTimeField(default=timezone.now)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["ticket", "user"], name="engineering_reader_unique")]


class SupportReadReceipt(models.Model):
    ticket = models.ForeignKey(Ticket, on_delete=models.CASCADE, related_name="read_receipts")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    message_id = models.PositiveBigIntegerField(default=0)
    read_at = models.DateTimeField(default=timezone.now)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["ticket", "user"], name="support_reader_unique")]


class EngineeringActivity(models.Model):
    ticket = models.ForeignKey(EngineeringTicket, on_delete=models.CASCADE, related_name="activity")
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    kind = models.CharField(max_length=40)
    changes = models.JSONField(default=dict)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-pk"]


class EngineeringLabel(models.Model):
    organization = models.ForeignKey("organizations.Organization", on_delete=models.CASCADE)
    name = models.CharField(max_length=40)
    color = models.CharField(max_length=7, default="#0f766e")
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["name", "pk"]
        constraints = [models.UniqueConstraint(Lower("name"), "organization", name="engineering_label_org_name")]
