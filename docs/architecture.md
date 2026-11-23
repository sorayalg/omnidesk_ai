# Architecture and design decisions

OmniDesk AI connects organization-scoped customer conversations to collaborative engineering investigations. This document explains the current implementation and its tradeoffs for a source-code reviewer.

## Request and data flow

```text
Browser / React
      | same-origin HTTP, session cookie, CSRF token
      v
Django pages + REST API ----------------> PostgreSQL
      |                                    persistent workspace data
      +-------------------------------> Redis
      |                                    expiring browser presence
      +-------------------------------> Google OAuth / Gmail / Calendar
      +-------------------------------> Configured AI provider

Gmail worker --------------------------> Gmail API
      +-------------------------------> PostgreSQL
```

React assets are built with Vite and served through the Django application. The development environment runs the web application, asset watcher, PostgreSQL, Redis, and a Gmail synchronization worker through Compose.

## Module boundaries

| Module | Responsibility | Useful entry points |
| --- | --- | --- |
| Accounts | Login, verification, membership changes, presence | `apps/accounts/permissions.py`, `member_services.py`, `presence.py` |
| Organizations | Tenant identity and timezone | `apps/organizations/models.py` |
| Subscriptions | Time-bounded workspace entitlement | `apps/subscriptions/models.py` |
| Invitations | Expiring team invitations and acceptance | `apps/invitations/services.py` |
| Tickets | Mail ingestion, replies, assignment, engineering, analytics | `apps/tickets/services.py`, `engineering.py`, `engineering_workflow.py` |
| AI assistance | Provider calls, request budgets, usage records | `apps/tickets/ai_summary.py`, `ai_usage.py` |
| Calendar | Personal events, meeting invitations, Google connection | `apps/calendar/` |
| Frontend | Workspace views and browser interaction | `frontend/src/components/`, `frontend/src/pages/` |

Paths within the entry-point column are relative to the module directory where abbreviated.

## Important relationships

- An organization contains its members, subscription, mailboxes, tickets, and events.
- A support ticket belongs to a mailbox and contains customer/support messages.
- A support ticket can have one engineering referral, with its own assignment, status, documents, comments, and activity.
- Read tracking is per user; opening a list does not imply reading the underlying conversation or investigation.
- Google Calendar connections belong to individual members, while support mailboxes are organization resources.

## Decisions and tradeoffs

### Same-origin sessions

The browser uses Django sessions and CSRF protection instead of storing authentication tokens in browser storage. Django handles authorization for both page requests and APIs. This keeps the local frontend/backend integration simple; it also requires intentional configuration if the application is later split across origins.

### Tenant checks and transactional mutations

Workspace permissions require an eligible active, verified organization member and a valid subscription. Resource queries also restrict records to the authenticated organization. Sensitive mutations recheck access while holding database locks. This is intended to protect invariants such as retaining an eligible administrator and handling concurrent ownership changes.

Tests cover cross-organization and unauthorized access scenarios. This is useful evidence, but not a substitute for an independent security audit.

### Separate email synchronization worker

Gmail synchronization runs outside browser requests. Synchronization checkpoints, failure classification, retry scheduling, and reconciliation help recover from provider or network failures. Delivery uncertainty is represented explicitly rather than blindly retrying a potentially sent reply.

Polling is straightforward to operate for a prototype, with a tradeoff in latency and provider requests. The worker is a long-running process and needs restarting after code changes.

### Short-lived presence in Redis

Presence uses expiring browser heartbeats rather than frequent database writes. It reports approximate availability and device categories. An unavailable Redis store must not be interpreted as proof that a member is offline or as an authentication failure.

### AI as reviewed assistance

Provider requests are made on the server. Drafting does not automatically send a reply or create an engineering referral. Organization request budgets and operational usage logs constrain usage. The implementation integrates existing models; it does not train a custom model or claim a novel AI algorithm.

### Explicit development scope

The current Compose configuration runs Django's development server. Production operation still needs deployment configuration, HTTPS, secret management, backups and restoration checks, monitoring, and live integration verification.

Large frontend components and compact backend sections are maintainability targets. Extracting coherent view sections and clarifying serialization/validation boundaries would make subsequent changes easier to review.
