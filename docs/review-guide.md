# Source review and validation guide

## A short review path

The current committed application implementation and this portfolio package are available on the default `main` branch. For a local review:

```sh
git switch main
git pull --ff-only origin main
```

Uncommitted local development changes are not included in this published version.

1. Read the [README](../README.md) for the problem and product workflow.
2. Open the [product tour](product-tour.md) to see the real interface with synthetic records.
3. Read the [architecture notes](architecture.md) for boundaries and tradeoffs.
4. Inspect one end-to-end workflow: `apps/tickets/services.py` → `apps/tickets/engineering.py` → `frontend/src/components/Engineering.jsx`.
5. Inspect access controls in `apps/accounts/permissions.py`, membership mutations in `apps/accounts/member_services.py`, and representative tests below.

## Representative tests

| Concern | Test modules |
| --- | --- |
| Login, verification, and membership | `apps/accounts/test_signup.py`, `test_session_api.py`, `test_member_management.py` |
| Organization isolation and permissions | `apps/accounts/test_permissions.py`, `apps/tickets/test_engineering.py` |
| Gmail recovery and uncertain delivery | `apps/tickets/test_sync_recovery.py`, `tests.py` |
| Engineering workflow and planning | `apps/tickets/test_workflow.py`, `test_planning.py` |
| AI budgets, failures, and cached drafts | `apps/tickets/test_ai_usage.py`, `test_support_drafts.py` |
| Calendar | `apps/calendar/tests.py` |
| Frontend API, CSRF, draft storage, presence | `frontend/tests/*.test.js` |

Abbreviated paths in each row share the directory of the first fully qualified file.

## Recorded verification

On November 24, 2026, backend security dependencies were updated: Django REST Framework is constrained to `>=3.18.2,<3.19` and cryptography to `>=50.0.0,<51`. The rebuilt local web and Gmail worker containers use **DRF 3.18.3** and **cryptography 50.0.2**. The rebuilt image passed **274 backend tests with no failures and 10 skipped**; the invitation/account-creation browser check also passed in the updated local environment. Dependency consistency, Django checks, and the pending-migration check passed. An OSV lookup of 27 local package/version entries (including the container's pip version, excluding optional browser tooling) reported no known advisories at the time of this check. This is a bounded dependency check, not a security certification or a live Google/SMTP integration test.

After completing invitation onboarding and member removal on November 23, 2026, the final application passed **274 backend tests with no failures and 10 skipped**, **21 frontend tests**, the **Vite build**, and a real-browser check that accepts an invitation, creates an account, and signs in. The migration consistency check reported no pending model changes. The previously uncommitted membership and invitation changes are now included.

The merged application prepared for `main` was checked separately on November 23, 2026: **272 backend tests run with no failures and 10 skipped**, **21 frontend tests passed**, and the **Vite build succeeded**. The smaller backend count compared with the working-tree snapshot below reflects the uncommitted development changes excluded from this merge.

On November 23, 2026, checks against the local development working tree produced:

- Django suite: **274 tests run, no failures, 10 skipped** using `config.test_settings`.
- Frontend unit suite: **21 passed**.
- Vite frontend build: **completed successfully**.

These are a dated snapshot, not a claim about every future commit. The working tree included ongoing invitation and membership changes. The documentation/media publication does not publish those application changes. Re-run the commands against the exact checkout under review.

The isolated backend settings use SQLite and in-memory email. Skipped checks are not treated as verified; in particular, database-specific concurrency behavior and real Redis availability require their intended environment. Automated provider tests use mocked transports. These results do not demonstrate real SMTP delivery, live Google synchronization, production load capacity, or AI output quality.

## Reproduce the checks

After installing `requirements.txt` into a Python virtual environment:

```sh
python manage.py test --settings=config.test_settings --noinput
```

From `frontend/`, with a supported Node.js version:

```sh
npm ci
npm test
npm run build
```

Use the README's Compose setup for PostgreSQL-backed execution. Tests that explicitly depend on PostgreSQL or Redis need those services and the normal application settings.

## Recreate the portfolio media

The capture uses an isolated Django test database with fictional users, tickets, engineering referrals, and a meeting. It does not read the development database or send external messages.

```sh
python -m pip install playwright
python -m playwright install ffmpeg
# On platforms without installed Edge, also install Chromium:
# python -m playwright install chromium
python frontend/tests/capture_portfolio.py
```

Build frontend assets first. On Windows the script uses installed Microsoft Edge. It writes screenshots and a silent WebM walkthrough under `docs/media/`. Generated records exist only in the temporary test database. Media captures the working tree used for execution and should be regenerated when the interface changes materially.

## What remains to demonstrate

- A live configured email/Google workflow, including reconnect and recovery behavior.
- A production deployment with operational monitoring and verified backups.
- Measured usability and value with actual support/engineering teams.
- A systematic evaluation of draft correctness and missing information if presenting the AI feature as research.
