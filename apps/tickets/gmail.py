"""Google OAuth and Gmail transport. Credentials never leave the server."""
import base64
import json
from cryptography.fernet import Fernet
from django.conf import settings
from google.auth.transport.requests import AuthorizedSession
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import Flow

SCOPES = ["https://www.googleapis.com/auth/gmail.readonly", "https://www.googleapis.com/auth/gmail.send"]
ROOT = "https://gmail.googleapis.com/gmail/v1/users/me/"


def configured():
    try:
        Fernet(settings.GMAIL_TOKEN_ENCRYPTION_KEY.encode())
        return bool(settings.GMAIL_CLIENT_ID and settings.GMAIL_CLIENT_SECRET)
    except (ValueError, TypeError):
        return False


def flow(state=None, verifier=None):
    return Flow.from_client_config({"web": {
        "client_id": settings.GMAIL_CLIENT_ID, "client_secret": settings.GMAIL_CLIENT_SECRET,
        "auth_uri": "https://accounts.google.com/o/oauth2/auth",
        "token_uri": "https://oauth2.googleapis.com/token",
    }}, scopes=SCOPES, state=state, code_verifier=verifier,
        redirect_uri=settings.GMAIL_REDIRECT_URI)


def encrypt(credentials):
    return Fernet(settings.GMAIL_TOKEN_ENCRYPTION_KEY.encode()).encrypt(credentials.to_json().encode()).decode()


class Gmail:
    def __init__(self, mailbox=None, credentials=None):
        if credentials is None:
            data = Fernet(settings.GMAIL_TOKEN_ENCRYPTION_KEY.encode()).decrypt(mailbox.encrypted_credentials.encode())
            credentials = Credentials.from_authorized_user_info(json.loads(data), SCOPES)
        self.credentials = credentials
        self.session = AuthorizedSession(credentials)

    def call(self, path, params=None, body=None):
        response = self.session.request("POST" if body is not None else "GET", ROOT + path,
                                        params=params, json=body, timeout=30)
        response.raise_for_status()
        return response.json()

    def profile(self):
        return self.call("profile")

    def send(self, thread_id, raw):
        return self.call("messages/send", body={"threadId": thread_id,
                         "raw": base64.urlsafe_b64encode(raw).decode()})
