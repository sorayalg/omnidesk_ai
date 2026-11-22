# Personal Google Calendar connection

Each member can connect their own Google account to create a Google Calendar event and a Google Meet link for an existing OmniDesk meeting. Invitations remain in OmniDesk; no Google guest invitation is sent. Existing Google Calendar events are not imported. Subsequent edits or deletions in either calendar are not synchronized; update both if needed. Disconnect removes stored credentials locally but does not revoke access at Google or delete Google events.

## Setup

1. Enable Google Calendar API in the Google Cloud project. Configure the OAuth consent screen; add each account as a test user when the app is in testing.
2. Add `http://localhost:8001/api/calendar/google/callback/` to the OAuth web client's authorized redirect URIs. Production needs its own HTTPS redirect URI.
3. The existing Gmail client ID, secret and Fernet encryption key are reused by default. Optionally set `GOOGLE_CALENDAR_CLIENT_ID`, `GOOGLE_CALENDAR_CLIENT_SECRET`, `GOOGLE_CALENDAR_TOKEN_ENCRYPTION_KEY` and `GOOGLE_CALENDAR_REDIRECT_URI` in `.env`. Keep the encryption key stable. Restart the web service after changes.
4. Each user opens Calendar, chooses Connect Google and grants access. Create and save a meeting, reopen it, then choose Generate Google Meet. If Google is still preparing the link, retry after a few seconds.

The Google permission covers events on calendars owned by the account, including create, update and delete access; OmniDesk currently uses it only to create and retrieve its own meeting events. Provider errors do not expose tokens. Configure proxy/access logs to omit OAuth callback query strings. Google may require app verification for public use, and testing-mode refresh tokens can expire.
