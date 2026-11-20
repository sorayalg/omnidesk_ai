# Shared Gmail ticket inbox

All active, verified members with a valid organization subscription can read,
reply to, resolve and reopen their organization's tickets. Only organization
admins can connect or disconnect Google accounts. Data is isolated by organization.

## Local setup

1. Create a Google Cloud project and enable the Gmail API.
2. Configure the Google OAuth consent screen and a Web application OAuth client.
   In testing mode, add both support accounts as test users.
3. Register this exact authorized redirect URI:
   `http://localhost:8001/api/tickets/gmail/callback/`.
4. Set these variables in the ignored `.env` file (never commit credentials):

   ```dotenv
   GMAIL_CLIENT_ID=your-client-id
   GMAIL_CLIENT_SECRET=your-client-secret
   GMAIL_REDIRECT_URI=http://localhost:8001/api/tickets/gmail/callback/
   GMAIL_TOKEN_ENCRYPTION_KEY=your-fernet-key
   ```

   Generate the encryption key locally with:

   ```powershell
   .venv/Scripts/python.exe -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
   ```

   Keep this key stable and back it up securely. Changing or losing it requires
   reconnecting mailboxes. No Google account password is stored.
5. Build and apply the database migration before starting the worker:

   ```powershell
   docker compose build web gmail-worker
   docker compose run --rm --no-deps web python manage.py migrate
   docker compose up -d
   ```

6. Sign in as the organization admin, open **Tickets**, and choose **Connect Gmail**.
   Approve Google access for the first support account, then repeat for the second.
   Members can open `/tickets/` or use the Tickets link on their account page.

The requested Gmail scopes are `gmail.readonly` and `gmail.send`. Before public
deployment, check Google's current consent verification requirements. External
apps in testing mode can have short-lived refresh tokens; testing is not a
permanent production connection. Use HTTPS and a production redirect URI when
deploying. Configure proxy/access logs to omit OAuth callback query parameters.

## Behavior

- Only messages arriving after the initial mailbox connection are imported.
- The worker polls Gmail history every 30 seconds. Repeated events are deduplicated.
  Expired history cursors trigger a bounded-by-connection-date rescan.
- Each mailbox/thread pair is one ticket. A message delivered independently to
  both mailboxes can create two tickets; cross-mailbox merging is not implemented.
- New customer messages enter **Pending**. A confirmed outgoing reply becomes
  **First replied**. Members explicitly mark a ticket **Resolved**.
  A subsequent customer message reopens it as **Pending**.
- Replies use the original mailbox and customer address. Sending from Gmail
  directly is also detected for tracked conversations.
- An uncertain send is never retried automatically. Check Gmail first. Polling
  reconciles matching sent messages using their RFC Message-ID.
- Message bodies are rendered as text. Attachments remain in Gmail. Bodies are
  limited to 100,000 characters, and replies to 20,000 characters.
- Disconnect removes locally stored credentials and stops synchronization;
  historical tickets remain. Revoke the app in Google account settings as well
  if Google access should be removed entirely.

## Validation

Backend tests use mocked Google transport; they do not read or send real email.
An end-to-end live test requires connecting the support accounts and sending a
test email after connection, replying in OmniDesk, resolving, then replying again
as the customer to confirm reopening.

References: [Google OAuth](https://developers.google.com/identity/protocols/oauth2/web-server),
[Gmail synchronization](https://developers.google.com/workspace/gmail/api/guides/sync),
[Gmail threads](https://developers.google.com/workspace/gmail/api/guides/threads).
