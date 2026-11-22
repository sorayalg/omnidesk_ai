from django.test import TestCase
from django.urls import reverse
from apps.accounts.test_member_management import MemberManagementSetup


class CalendarTests(MemberManagementSetup, TestCase):
    def test_personal_events_are_private_even_from_admin(self):
        agent = self.member("agent@example.com")
        self.client.force_login(agent)
        url = reverse("calendar:list")
        data = {"title": "Private task", "kind": "task", "starts_at": "2026-11-22T10:00:00Z", "ends_at": "2026-11-22T11:00:00Z"}
        response = self.client.post(url, data, format="json")
        self.assertEqual(response.status_code, 201)
        detail = reverse("calendar:detail", args=[response.data["id"]])
        self.client.force_login(self.admin)
        listing = self.client.get(url, {"start": "2026-11-01T00:00:00Z", "end": "2026-12-01T00:00:00Z"})
        self.assertEqual(listing.data["results"], [])
        self.assertEqual(self.client.patch(detail, {"title": "Changed"}, format="json").status_code, 404)
        self.assertEqual(self.client.delete(detail).status_code, 404)
        self.client.force_login(agent)
        self.assertEqual(self.client.patch(detail, {"completed": True}, format="json").status_code, 200)
        self.assertEqual(self.client.delete(detail).status_code, 204)

    def test_rejects_invalid_times(self):
        response = self.client.post(reverse("calendar:list"), {"title": "Bad", "kind": "meeting", "starts_at": "2026-11-22T11:00:00Z", "ends_at": "2026-11-22T10:00:00Z"}, format="json")
        self.assertEqual(response.status_code, 400)

    def test_reminder_choices_are_saved_and_validated(self):
        url = reverse("calendar:list")
        payload = {"title": "Meeting", "kind": "meeting", "starts_at": "2026-11-22T10:00:00Z", "ends_at": "2026-11-22T11:00:00Z", "reminder_minutes": 15}
        response = self.client.post(url, payload, format="json")
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.data["reminder_minutes"], 15)
        payload["reminder_minutes"] = 7
        self.assertEqual(self.client.post(url, payload, format="json").status_code, 400)

    def test_meeting_invitations_require_acceptance_and_stay_scoped(self):
        member = self.member("invitee@example.com")
        outsider = self.member("other@example.com")
        payload = {"title": "Planning", "kind": "meeting", "starts_at": "2026-11-22T10:00:00Z", "ends_at": "2026-11-22T11:00:00Z", "meeting_url": "https://meet.example.com/room"}
        event = self.client.post(reverse("calendar:list"), payload, format="json").data
        self.assertEqual(self.client.post(reverse("calendar:invite", args=[event["id"]]), {"members": [member.pk]}, format="json").status_code, 200)
        self.client.force_login(member)
        params = {"start": "2026-11-01T00:00:00Z", "end": "2026-12-01T00:00:00Z"}
        self.assertEqual(self.client.get(reverse("calendar:list"), params).data["results"], [])
        invite = self.client.get(reverse("calendar:invitations")).data["results"][0]
        self.assertEqual(self.client.post(reverse("calendar:invitation-response", args=[invite["id"]]), {"status": "accepted"}, format="json").status_code, 200)
        self.assertEqual(self.client.get(reverse("calendar:list"), params).data["results"][0]["meeting_url"], payload["meeting_url"])
        self.assertEqual(self.client.patch(reverse("calendar:detail", args=[event["id"]]), {"title": "Changed"}, format="json").status_code, 404)
        self.client.force_login(outsider)
        self.assertEqual(self.client.get(reverse("calendar:list"), params).data["results"], [])
        self.assertEqual(self.client.get(reverse("calendar:invitations")).data["results"], [])

    def test_rejects_insecure_meeting_link(self):
        data = {"title": "Meeting", "kind": "meeting", "starts_at": "2026-11-22T10:00:00Z", "ends_at": "2026-11-22T11:00:00Z", "meeting_url": "http://example.com"}
        self.assertEqual(self.client.post(reverse("calendar:list"), data, format="json").status_code, 400)

    def test_google_connection_is_per_member_and_oauth_state_required(self):
        from .models import GoogleCalendarConnection
        member = self.member("googlemember@example.com")
        GoogleCalendarConnection.objects.create(owner=self.admin, organization=self.organization, encrypted_credentials="ciphertext")
        self.client.force_login(member)
        self.assertFalse(self.client.get(reverse("calendar:google-status")).data["connected"])
        response = self.client.get(reverse("calendar:google-callback"), {"state": "wrong", "code": "test"})
        self.assertEqual(response.status_code, 302)
        self.assertFalse(GoogleCalendarConnection.objects.filter(owner=member).exists())

    def test_google_meet_only_available_to_owner(self):
        member = self.member("member@example.com")
        data = {"title": "Meeting", "kind": "meeting", "starts_at": "2026-11-22T10:00:00Z", "ends_at": "2026-11-22T11:00:00Z"}
        event = self.client.post(reverse("calendar:list"), data, format="json").data
        self.client.force_login(member)
        response = self.client.post(reverse("calendar:google-meet", args=[event["id"]]), {}, format="json")
        self.assertEqual(response.status_code, 404)

    def test_google_meet_creation_is_retryable_and_keeps_provider_id(self):
        from unittest.mock import MagicMock, patch
        from .models import GoogleCalendarConnection, CalendarEvent
        GoogleCalendarConnection.objects.create(owner=self.admin, organization=self.organization, encrypted_credentials="ciphertext")
        data = {"title": "Planning", "kind": "meeting", "starts_at": "2026-11-22T10:00:00Z", "ends_at": "2026-11-22T11:00:00Z"}
        event = self.client.post(reverse("calendar:list"), data, format="json").data
        client = MagicMock()
        client.get.return_value.status_code = 404
        client.post.return_value.json.return_value = {"hangoutLink": "https://meet.google.com/abc-defg-hij"}
        with patch("apps.calendar.google.session", return_value=client):
            response = self.client.post(reverse("calendar:google-meet", args=[event["id"]]), {}, format="json")
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.data["meeting_url"], "https://meet.google.com/abc-defg-hij")
            self.assertTrue(CalendarEvent.objects.get(pk=event["id"]).google_event_id)
            self.client.post(reverse("calendar:google-meet", args=[event["id"]]), {}, format="json")
            self.assertEqual(client.post.call_count, 1)
