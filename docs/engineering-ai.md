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
