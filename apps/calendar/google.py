"""Per-member Google Calendar OAuth and Meet creation."""
import json
import secrets
import time
import uuid
from urllib.parse import quote

from cryptography.fernet import Fernet
from django.conf import settings
from django.db import transaction
from django.shortcuts import get_object_or_404, redirect
from google.auth.transport.requests import AuthorizedSession
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import Flow
from rest_framework.response import Response

from apps.accounts.permissions import HasActiveOrganization
from apps.accounts.views import SessionAccountView
from .models import CalendarEvent, GoogleCalendarConnection
from .views import lock_member

SCOPES = ["https://www.googleapis.com/auth/calendar.events.owned"]
ROOT = "https://www.googleapis.com/calendar/v3/calendars/primary/events"


def configured():
    try:
        Fernet(settings.GOOGLE_CALENDAR_TOKEN_ENCRYPTION_KEY.encode())
        return bool(settings.GOOGLE_CALENDAR_CLIENT_ID and settings.GOOGLE_CALENDAR_CLIENT_SECRET)
    except (ValueError, TypeError):
        return False


def flow(state=None, verifier=None):
    return Flow.from_client_config({"web": {"client_id": settings.GOOGLE_CALENDAR_CLIENT_ID,
        "client_secret": settings.GOOGLE_CALENDAR_CLIENT_SECRET,
        "auth_uri": "https://accounts.google.com/o/oauth2/auth", "token_uri": "https://oauth2.googleapis.com/token"}},
        scopes=SCOPES, state=state, code_verifier=verifier, redirect_uri=settings.GOOGLE_CALENDAR_REDIRECT_URI)


def session(connection):
    raw = Fernet(settings.GOOGLE_CALENDAR_TOKEN_ENCRYPTION_KEY.encode()).decrypt(connection.encrypted_credentials.encode())
    return AuthorizedSession(Credentials.from_authorized_user_info(json.loads(raw), SCOPES))


class Connection(SessionAccountView):
    permission_classes = [HasActiveOrganization]

    def get(self, request):
        return Response({"configured": configured(), "connected": GoogleCalendarConnection.objects.filter(owner=request.user, organization_id=request.user.organization_id).exists()})

    def delete(self, request):
        with transaction.atomic():
            actor = lock_member(request.user)
            GoogleCalendarConnection.objects.filter(owner=actor, organization_id=actor.organization_id).delete()
        return Response(status=204)


class Connect(SessionAccountView):
    permission_classes = [HasActiveOrganization]

    def post(self, request):
        if not configured():
            return Response({"code": "google_calendar_not_configured"}, status=503)
        verifier = secrets.token_urlsafe(64)
        oauth = flow(verifier=verifier)
        url, state = oauth.authorization_url(access_type="offline", prompt="consent", include_granted_scopes="false")
        request.session["calendar_oauth"] = {"state": state, "verifier": verifier, "created": time.time(), "user": request.user.pk, "organization": request.user.organization_id}
        return Response({"url": url})


class Callback(SessionAccountView):
    permission_classes = [HasActiveOrganization]

    def get(self, request):
        pending = request.session.pop("calendar_oauth", {})
        state = request.query_params.get("state", "")
        valid = (pending and secrets.compare_digest(state, pending.get("state", "")) and time.time() - pending.get("created", 0) < 600 and pending.get("user") == request.user.pk and pending.get("organization") == request.user.organization_id)
        if not valid or "error" in request.query_params or not request.query_params.get("code"):
            return redirect("/calendar/?google=failed")
        try:
            oauth = flow(state=state, verifier=pending["verifier"])
            oauth.fetch_token(code=request.query_params["code"], timeout=30)
            if not oauth.credentials.refresh_token or (oauth.credentials.granted_scopes is not None and not set(SCOPES).issubset(oauth.credentials.granted_scopes)):
                raise ValueError("Missing access")
            encrypted = Fernet(settings.GOOGLE_CALENDAR_TOKEN_ENCRYPTION_KEY.encode()).encrypt(oauth.credentials.to_json().encode()).decode()
            with transaction.atomic():
                actor = lock_member(request.user)
                GoogleCalendarConnection.objects.update_or_create(owner=actor, defaults={"organization_id": actor.organization_id, "encrypted_credentials": encrypted})
        except Exception:
            return redirect("/calendar/?google=failed")
        return redirect("/calendar/?google=connected")


class Meet(SessionAccountView):
    permission_classes = [HasActiveOrganization]

    def post(self, request, pk):
        with transaction.atomic():
            actor = lock_member(request.user)
            event = get_object_or_404(CalendarEvent.objects.select_for_update(), pk=pk, owner=actor, organization_id=actor.organization_id, kind="meeting")
            connection = get_object_or_404(GoogleCalendarConnection, owner=actor, organization_id=actor.organization_id)
            if event.meeting_url:
                return Response({"meeting_url": event.meeting_url, "status": "ready"})
            if not event.google_event_id:
                event.google_event_id = uuid.uuid4().hex
                event.save(update_fields=["google_event_id"])
            event_id = event.google_event_id
            payload = {"id": event_id, "summary": event.title, "description": event.description,
                "start": {"dateTime": event.starts_at.isoformat()}, "end": {"dateTime": event.ends_at.isoformat()},
                "conferenceData": {"createRequest": {"requestId": event_id, "conferenceSolutionKey": {"type": "hangoutsMeet"}}}}
            encrypted = connection.encrypted_credentials
        try:
            client = session(connection)
            response = client.get(f"{ROOT}/{quote(event_id, safe='')}", timeout=15)
            if response.status_code == 404:
                response = client.post(ROOT, params={"conferenceDataVersion": 1}, json=payload, timeout=20)
            response.raise_for_status()
            body = response.json()
            url = body.get("hangoutLink", "")
            state = body.get("conferenceData", {}).get("createRequest", {}).get("status", {}).get("statusCode")
            if state == "failure":
                return Response({"code": "google_meet_failed"}, status=502)
            if url and url.startswith("https://meet.google.com/"):
                with transaction.atomic():
                    actor = lock_member(request.user)
                    event = get_object_or_404(CalendarEvent.objects.select_for_update(), pk=pk, owner=actor, organization_id=actor.organization_id, google_event_id=event_id, kind="meeting")
                    if not GoogleCalendarConnection.objects.filter(owner=actor, organization_id=actor.organization_id, encrypted_credentials=encrypted).exists():
                        return Response({"code": "connection_changed"}, status=409)
                    if not event.meeting_url:
                        event.meeting_url = url
                        event.save(update_fields=["meeting_url"])
                    return Response({"meeting_url": event.meeting_url, "status": "ready"})
            return Response({"status": "pending"}, status=202)
        except Exception:
            return Response({"code": "google_meet_unavailable"}, status=502)
