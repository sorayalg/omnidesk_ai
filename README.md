# OmniDesk AI

> **Code review:** The current application is on the [feat/ticket-analytics branch](https://github.com/sorayalg/omnidesk_ai/tree/feat/ticket-analytics). The default branch contains an earlier application version. Use the linked branch for the code, setup instructions, screenshots, and walkthrough.

**A collaborative support workspace that connects customer email, engineering work, and team scheduling.**

OmniDesk AI is a full-stack web application for organizations that handle customer requests through email. It brings incoming conversations into a shared ticket inbox, helps support staff coordinate replies, and lets them refer technical issues to engineers without losing the original customer context.

The project combines a Django REST backend with a React interface, PostgreSQL for persistent data, and Redis for browser presence. Optional integrations connect Gmail, Google Calendar, Google Meet, and an AI provider.

**Review this project:** [Screenshots and walkthrough](https://github.com/sorayalg/omnidesk_ai/blob/feat/ticket-analytics/docs/product-tour.md) Â· [Architecture and design decisions](https://github.com/sorayalg/omnidesk_ai/blob/feat/ticket-analytics/docs/architecture.md) Â· [Validation and review guide](https://github.com/sorayalg/omnidesk_ai/blob/feat/ticket-analytics/docs/review-guide.md)

![OmniDesk engineering board with fictional demonstration tickets](https://github.com/sorayalg/omnidesk_ai/blob/feat/ticket-analytics/docs/media/engineering-board.png)

*The real application, captured locally with synthetic data. No customer data or live service credentials are included.*

## The problem it addresses

When support and engineering work in separate tools, customer conversations, investigation notes, ownership, and meeting details can become difficult to follow. OmniDesk AI connects these activities in one organization workspace.

A typical workflow is:

1. A customer emails a connected support mailbox.
2. OmniDesk imports the conversation as a support ticket.
3. A team member takes ownership, reviews the conversation, and replies from the application.
4. If the issue needs technical investigation, support creates an engineering referral with relevant context and screenshots.
5. Engineers organize the investigation on a board, discuss findings, and record the result.
6. Support uses that result to follow up with the customer and resolve the ticket.

AI can help draft replies and engineering briefs. Users review the text before submitting it.

## Current features

### Organizations and team management

- Organization registration, email verification, and session-based login.
- Organization-scoped data and access checks.
- Administrator, manager, support agent, and engineer roles.
- Team invitations with expiring acceptance links.
- Member role changes, activation, deactivation, and soft removal.
- Protection against removing the last eligible organization administrator.
- Approximate online presence and device categories using Redis-backed browser heartbeats.
- Subscription-based workspace access, managed through Django admin.

### Shared support inbox

- Gmail connection through OAuth, without storing the Google account password.
- Background email synchronization through a dedicated worker.
- Conversation history, ticket assignment, and replies through the original mailbox.
- Pending, first-replied, and resolved ticket states.
- Reopening when a customer sends a new message to a resolved conversation.
- Per-user read tracking and saved reply drafts.
- Company and member activity analytics.

### Engineering workspace

- Structured referrals from support tickets.
- A board with **Pending**, **Queued**, **In progress**, and **Resolved** columns.
- Assignment, priorities, due dates, queue ordering, and organization labels.
- Engineering documents, investigation updates, comments, and images.
- Activity history, read receipts, and a team workload view.
- Recorded investigation results that support can use when responding to customers.

### AI assistance

- Draft customer replies and engineering referral briefs.
- Configurable Gemini or OpenAI integration.
- Organization-level daily request budgets and usage diagnostics.
- Draft preservation during navigation and page reloads within the same browser tab.
- Generated text remains editable and requires user action to send or create a referral.

### Calendar and meetings

- Personal calendar events and internal meeting invitations.
- Meeting-start notifications in the application.
- Optional personal Google Calendar connection.
- Creation of a Google Calendar event and Google Meet link for an existing OmniDesk meeting.

## Technology stack

| Layer | Technologies |
| --- | --- |
| Backend | Python, Django 5.2, Django REST Framework |
| Frontend | React 19, Vite, Tailwind CSS, Tiptap |
| Database | PostgreSQL 16 |
| Presence | Redis 7 |
| External integrations | Gmail API, Google Calendar API, Google OAuth |
| AI providers | Gemini or OpenAI, configured on the server |
| Local environment | Docker Compose, Node.js 22, Python 3.13 container images |

## Architecture

The React interface calls Django APIs using authenticated sessions and CSRF protection. Django applies organization and role checks before accessing workspace data. PostgreSQL stores accounts, tickets, engineering records, subscriptions, and calendar events. Redis stores short-lived presence information.

Docker Compose runs five services:

| Service | Responsibility |
| --- | --- |
| `web` | Django application and API, exposed at `http://localhost:8001` |
| `frontend` | Installs frontend dependencies and rebuilds browser assets on changes |
| `db` | PostgreSQL database |
| `redis` | Shared presence storage |
| `gmail-worker` | Polls connected Gmail mailboxes for new messages and updates |

The frontend build is served through Django; the Compose setup does not require a separate browser-facing Vite development server.

## Run locally

### 1. Prerequisites

- Git.
- Docker with Docker Compose; on Windows, Docker Desktop running Linux containers.
- Internet access to download dependencies and use external integrations.

Clone this repository and open a terminal in its root directory.

### 2. Create the environment file

Create a `.env` file beside `compose.yaml` using the following development configuration. Replace the example secret and password with your own values.

```dotenv
DJANGO_SECRET_KEY=replace-with-a-long-random-secret
POSTGRES_DB=omnidesk
POSTGRES_USER=omnidesk
POSTGRES_PASSWORD=replace-with-a-local-database-password
POSTGRES_HOST=db
POSTGRES_PORT=5432
PRESENCE_REDIS_URL=redis://redis:6379/1
PUBLIC_BASE_URL=http://localhost:8001

# Development: email content is printed in the web service logs.
EMAIL_BACKEND=django.core.mail.backends.console.EmailBackend
DEFAULT_FROM_EMAIL=noreply@omnidesk.example
```

The `.env` file is excluded from Git. Never commit credentials or API keys.

### 3. Build and initialize

```sh
docker compose build web gmail-worker
docker compose up -d db redis
docker compose run --rm --no-deps web python manage.py migrate
docker compose run --rm --no-deps web python manage.py createsuperuser
docker compose up -d
```

Open **http://localhost:8001**. The platform administration interface is available at **http://localhost:8001/admin/**.

To inspect startup or application logs:

```sh
docker compose logs --tail=100 web gmail-worker
```

### 4. Enable an organization workspace

The platform superuser and organization users serve different purposes. Use the superuser for platform administration; register an organization account to use the workspace.

1. Register an organization through the application.
2. Complete email verification. With the console email backend, find the verification link using `docker compose logs web`.
3. Sign in to Django admin with the platform superuser.
4. Create an **active subscription** for the organization with a start and end date covering the current time.
5. Sign in with the organization account to open the workspace and invite team members.

Registration and email verification do not automatically grant a subscription. Subscription records currently represent access entitlement; payment processing is outside the implemented scope.

## Real invitation and verification emails

Localhost can send real email through an external SMTP server. Replace the email settings in `.env` with credentials for your mail provider. For example, with a Gmail account configured for SMTP access:

```dotenv
EMAIL_BACKEND=django.core.mail.backends.smtp.EmailBackend
EMAIL_HOST=smtp.gmail.com
EMAIL_PORT=587
EMAIL_USE_TLS=True
EMAIL_HOST_USER=your-address@gmail.com
EMAIL_HOST_PASSWORD=your-google-app-password
DEFAULT_FROM_EMAIL=your-address@gmail.com
PUBLIC_BASE_URL=http://localhost:8001
```

Use an App Password where required by the Google account configuration, rather than the account's regular password. Apply environment changes by recreating the web service:

```sh
docker compose up -d --force-recreate web
```

An invitation link pointing to `localhost:8001` works when opened on the computer running the project. Access from another computer requires an address reachable from that computer and corresponding application host configuration.

SMTP handles account verification and team invitations. Connecting a Gmail support mailbox is a separate OAuth integration used for customer tickets.

## Optional integrations

The application does not include shared service credentials. Configure each integration with your own account before evaluating its live behavior.

| Integration | Setup guide |
| --- | --- |
| Gmail support inbox and background synchronization | [Gmail ticketing](https://github.com/sorayalg/omnidesk_ai/blob/feat/ticket-analytics/docs/gmail-ticketing.md) |
| Google Calendar and Google Meet | [Google Calendar](https://github.com/sorayalg/omnidesk_ai/blob/feat/ticket-analytics/docs/google-calendar.md) |
| AI drafts, providers, and request budgets | [Engineering AI](https://github.com/sorayalg/omnidesk_ai/blob/feat/ticket-analytics/docs/engineering-ai.md) |
| Engineering board, planning, and read tracking | [Engineering planning](https://github.com/sorayalg/omnidesk_ai/blob/feat/ticket-analytics/docs/engineering-planning.md) |
| Subscription administration | [Subscriptions](https://github.com/sorayalg/omnidesk_ai/blob/feat/ticket-analytics/apps/subscriptions/README.md) |
| Frontend development and checks | [Frontend](https://github.com/sorayalg/omnidesk_ai/blob/feat/ticket-analytics/frontend/README.md) |

## Suggested evaluation walkthrough

After initializing the database, verifying an organization account, and activating its subscription:

1. **Team:** invite a second account, accept the invitation, and inspect role management and presence.
2. **Support:** connect a Gmail mailbox, then send a new customer email to it after the connection. Check ticket import, assignment, and reply behavior.
3. **Engineering:** refer the ticket, assign an engineer, change its board state, add an investigation update, and record a resolution.
4. **AI (optional):** configure a provider, generate a draft using synthetic customer content, and review it before submitting.
5. **Calendar:** create a meeting and invite a member internally. With Google configured, generate a Meet link.
6. **Analytics:** inspect company and member activity after completing the workflow.

## Tests and checks

Run backend tests with the isolated test settings:

```sh
docker compose run --rm --no-deps web python manage.py test --settings=config.test_settings --noinput
```

These settings use an in-memory SQLite database and an in-memory email backend. Live Gmail, SMTP delivery, Google Calendar, and AI provider behavior require separately configured integration checks. Redis integration tests require a reachable Redis service and the appropriate environment.

With Node.js and npm installed locally, run frontend checks from the `frontend` directory:

```sh
npm ci
npm test
npm run build
```

These commands describe how to validate the project; they are not a statement that live external-service tests have been completed.

## Repository structure

```text
apps/
  accounts/        Authentication, organization members, and presence
  organizations/  Organization data and settings
  subscriptions/  Workspace access entitlement
  invitations/    Team invitation creation and acceptance
  tickets/        Gmail inbox, support, engineering, analytics, and AI
  calendar/       Personal events, meeting invitations, and Google Calendar
config/           Django settings, routing, and test configuration
frontend/         React interface, frontend tests, and Vite configuration
docs/             Integration and workflow documentation
locale/           Translation resources
compose.yaml      Local application services
Dockerfile        Application and frontend image build
```

## Current scope and limitations

- The repository is under active development and its Compose configuration uses Django's development server. Public deployment needs production settings and hosting configuration.
- Gmail synchronization imports messages arriving after a mailbox is connected; it does not import the complete historical inbox. Message attachments remain in Gmail.
- Google Calendar integration creates events and Meet links for OmniDesk meetings. Existing Google events are not imported, and later edits or deletions are not synchronized between calendars.
- Calendar invitations remain internal to OmniDesk; the Calendar integration does not send Google guest invitations.
- Presence is an approximate indication of browser availability, rather than a measurement of attendance or working hours.
- External email delivery and AI generation depend on provider credentials, connectivity, and account limits. Automated tests use simulated transports where applicable.
- AI drafts can contain errors and should be reviewed before use. Ticket content is sent to the configured provider when requesting generation.
