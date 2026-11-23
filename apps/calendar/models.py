from django.conf import settings
from django.db import models


class CalendarEvent(models.Model):
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="calendar_events")
    organization = models.ForeignKey("organizations.Organization", on_delete=models.CASCADE)
    title = models.CharField(max_length=200)
    description = models.TextField(blank=True, max_length=5000)
    kind = models.CharField(max_length=10, choices=[("meeting", "Meeting"), ("task", "Task")])
    starts_at = models.DateTimeField()
    ends_at = models.DateTimeField()
    google_event_id = models.CharField(max_length=64, blank=True, editable=False)
    meeting_url = models.URLField(max_length=2048, blank=True)
    completed = models.BooleanField(default=False)
    reminder_minutes = models.PositiveIntegerField(null=True, blank=True, choices=[(0, "At start"), (5, "5 minutes"), (15, "15 minutes"), (30, "30 minutes"), (60, "1 hour"), (1440, "1 day")])
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["starts_at", "id"]
        indexes = [models.Index(fields=["owner", "starts_at"], name="calendar_ca_owner_i_6a864a_idx")]


class CalendarInvitation(models.Model):
    event = models.ForeignKey(CalendarEvent, on_delete=models.CASCADE, related_name="invitations")
    invitee = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="calendar_invitations")
    status = models.CharField(max_length=10, choices=[("pending", "Pending"), ("accepted", "Accepted"), ("declined", "Declined")], default="pending")

    class Meta:
        constraints = [models.UniqueConstraint(fields=["event", "invitee"], name="calendar_unique_invitation")]


class GoogleCalendarConnection(models.Model):
    owner = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="google_calendar_connection")
    organization = models.ForeignKey("organizations.Organization", on_delete=models.CASCADE)
    encrypted_credentials = models.TextField()
