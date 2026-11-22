# AI engineering referral drafts

Create a Gemini API key at https://aistudio.google.com/api-keys and set server environment variables in `.env`:

```dotenv
AI_SUMMARY_PROVIDER=gemini
GEMINI_API_KEY=your-key
GEMINI_SUMMARY_MODEL=gemini-3.5-flash-lite
```

Recreate the web service after changing its environment: `docker compose up -d --no-deps web`.
The key stays on the server. No database migration is required for AI drafts.

Open a support ticket, choose **Refer to engineering**, then **Draft with AI**.
Review/edit the generated text and choose **Create engineering ticket** to send it.
Draft generation does not create a referral or send an email.

The request sends the subject and all stored message bodies in chronological order to the configured provider. Gemini uses generateContent; OpenAI uses the Responses API with `store: false`. Attachment contents are not available. Message truncation is disclosed to the model. Conversations above 250,000 serialized characters return an error rather than silently dropping messages. Each user can request five drafts per minute. Provider errors preserve the current draft and do not expose provider response bodies.

API reference: https://developers.openai.com/api/reference/resources/responses/methods/create

Gemini is the default. Stay on a Google project without paid billing for free-tier testing; quotas and regional availability apply. Free-tier content may be used to improve Google products, so use synthetic tickets without sensitive data. See https://ai.google.dev/gemini-api/docs/pricing . There is no automatic fallback to a paid provider.

To explicitly use OpenAI instead, set `AI_SUMMARY_PROVIDER=openai`, `OPENAI_API_KEY`, and optionally `OPENAI_SUMMARY_MODEL`.


## Usage limits and diagnostics

Every organization has a daily AI request budget (default: 100). A platform administrator can change it under **AI quotas** in Django admin, including setting it to zero. The day follows the organization's timezone. Both support reply drafts and engineering briefs share this budget. Cached support drafts do not consume it again. Failed provider calls count toward the limit because they may have been processed remotely. There is no automatic paid-provider fallback.

The company analytics page shows today's used, remaining, successful and failed requests. AI usage days and request logs in platform admin record provider, model, purpose, user, result and token counts returned by the provider. They do not retain prompts, generated text, API keys or raw provider errors. These token counts are operational usage, not a price estimate or a replacement for the provider's billing dashboard.

## Draft preservation

Reply text, engineering edits, referral fields and comment text are kept in session storage for up to eight hours. Keys include company and user identity. Successful sending/saving clears the corresponding draft; signing out clears all app drafts. Drafts survive page reloads and navigation within the same browser tab. Closing the tab ends that storage session. Unsent comment image files need to be reselected after reopening; images already uploaded to the support ticket remain available on the server. If browser storage is unavailable, the UI preserves the in-memory draft but cannot restore it after closing the page.

## Applying updates

After schema changes, run `docker compose exec -T web python manage.py migrate`, then restart the long-running worker with `docker compose restart gmail-worker`. The web development server reloads code; the mail worker does not. Check the email intake indicator after a deployment. The Sync action imports mail and then refreshes list and conversation data; it is limited to two manual sync requests per minute per organization.
