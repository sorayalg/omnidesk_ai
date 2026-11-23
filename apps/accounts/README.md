# Organization member directory

`GET /api/accounts/members/` is a read-only, session-authenticated directory for
verified organization administrators with an active organization and a valid
subscription. Anonymous users, agents, managers, internal staff, and suspended
accounts receive `403`. Authorization is checked on every request.

The server always derives the organization from the authenticated account;
query parameters cannot select another tenant. The directory includes the
administrator and all organization accounts, including inactive and unverified
ones. Pending invitations remain in the invitation API until accepted.

Responses use `Cache-Control: no-store` and standard page-number pagination:

```json
{
  "count": 1,
  "next": null,
  "previous": null,
  "results": [
    {
      "id": 12,
      "first_name": "Alex",
      "last_name": "Morgan",
      "email": "alex@example.com",
      "role": "admin",
      "status": "active",
      "last_login": null,
      "presence": "offline",
      "devices": []
    }
  ]
}
```

Pages contain at most 50 accounts, ordered by last name, first name, and primary
key. Request another page with `?page=2`; an invalid page returns `404`.
`POST`, `PUT`, `PATCH`, and `DELETE` are unsupported.

## Member access changes

`PATCH /api/accounts/members/<id>/` is available only to eligible organization
administrators and requires CSRF protection. It accepts `role`, `is_active`, or
both, and returns the updated member in the directory schema:

```json
{"role": "manager", "is_active": true}
```

All other fields are rejected, including organization, email, verification,
staff/superuser flags, passwords, and session versions. Foreign, internal, and
missing target accounts all return the same `404` response. The list endpoint
remains read-only; the detail endpoint supports PATCH, DELETE, and OPTIONS.

`DELETE /api/accounts/members/<id>/` removes a member from the directory and
revokes their access without deleting their work history. Removal deactivates
the account, invalidates its sessions, disables its password, removes its stored
Google Calendar connection, and replaces its email with an internal placeholder.
The original email can then be invited again as a separate account. Removed
accounts cannot be reactivated through PATCH. Administrators cannot remove
themselves or members of another organization.

- Every organization must retain at least one active, email-verified admin.
  Removing the last one returns `409` with `code: "last_admin"`.
- To hand over management, promote an active verified member, have them sign in
  to verify access, then demote or deactivate the departing administrator.
  Multiple administrators are supported.
- Reactivating an unverified account returns `400` (`unverified_account`).
  Promoting an inactive or unverified member to admin returns `400`
  (`ineligible_admin`); a verified inactive member can be activated and promoted
  atomically in one request.
- Mutations take an organization row lock and re-read the actor's privileges
  after acquiring it. Member changes and invitation mutations share that lock
  and authorization helper. Concurrent changes cannot both remove the last
  administrator through these APIs.

Deactivation increments a server-only session version, invalidating all previous
session authentication hashes permanently. Reactivation requires a fresh login;
old cookies do not regain access. Migration 0003 initializes existing accounts
at version zero, preserving their current sessions and password hashes. Secret
key fallbacks remain supported. Presence keys include the version so an old
device cannot reappear online if Redis cleanup temporarily fails.

The Team page provides Manage member settings with a separate confirmation
before saving. If an admin demotes themselves, the browser returns to their
account page; self-deactivation logs them out. These APIs do not implement a
support-assisted recovery workflow for an unreachable sole administrator.

- `role`: `admin`, `manager`, or `agent`.
- `status`: `unverified` when email is unverified; otherwise `active` or `inactive`
  based on the account activation flag. This is account status, not online presence.
- `last_login`: the latest successful Django login as an ISO 8601 timestamp, or
  `null` when there has been none. It does not measure working hours or logout
  time. The React directory displays timestamps in the browser's local timezone.
- `presence`: `online` for a recent browser heartbeat, `offline` when none is
  current, or `unknown` when Redis is unavailable. Inactive/unverified accounts
  always show offline. Account activation and presence are independent columns.
- `devices`: distinct current online device categories in stable order:
  `desktop`, `mobile`, `tablet`, `unknown`. Empty for offline accounts or when
  availability is unknown. No session identifiers or raw browser headers are exposed.

Password hashes, verification tokens, permissions, and internal account fields
are excluded from both the query projection and response schema.

The Team page has separate Members and Team invitations tables, each with its
own pagination and Refresh action. Member queries run only while Team is open,
abort on navigation, and hide protected results if access is revoked. Accepted
invitations appear in Members after refreshing the directory.

## Browser presence

`POST /api/accounts/presence/` accepts an empty JSON object (`{}`). A valid session,
CSRF token, verified active organization account, active organization, and valid
subscription are required. All organization roles can report their own presence;
the member directory remains admin-only. Identity fields are rejected. Success
returns `204`; Redis failure returns `503` without changing authentication.

The authenticated React app sends a heartbeat immediately and then every 30
seconds after a response. The login page sends none. Expired or revoked sessions
stop heartbeats; transient failures retry. Logout stops the current tab's loop
and removes only that session's presence entry, leaving other devices online.
Closing a browser or losing connectivity relies on expiry rather than unload
requests. Hidden or suspended tabs may be throttled by the browser.

Redis sorted sets hold session fingerprints with a 90-second deadline, using
Redis's own clock and atomic writes. Keys include the organization and user IDs;
raw session IDs, passwords, and login tokens are never stored. Reads are batched
for each directory page and never extend presence. Expired sessions are pruned
on writes, and idle user keys expire automatically. No database migrations or
per-heartbeat user writes are needed.

The Team directory polls every 30 seconds while visible, refreshes on return to
the tab, and preserves its rows during background updates. Failed polling marks
old presence values unavailable. A Redis outage does not prevent member listing
or logout. If cleanup fails during logout, an old entry can remain until expiry.
Status changes may take up to the expiry window plus a polling interval to show;
this is approximate browser availability, not proof of attention or working time.

Configure `PRESENCE_REDIS_URL` for the private shared Redis service (Compose
default: `redis://redis:6379/1`). Presence uses an isolated key prefix and does not
change the existing application cache or throttle configuration.

### Device hints

Each heartbeat derives a coarse device label from its `User-Agent` header, not
from client-provided JSON or the session ID. The parser recognizes common desktop,
phone, and tablet browser patterns. Missing, oversized, bot, or unrecognized
headers produce `unknown`. A desktop label covers both laptops and desktops;
tablet desktop mode and spoofed headers can misidentify a device. These labels
never influence authentication or authorization.

Only the fixed device category is appended to the session fingerprint in Redis.
Raw User-Agent strings are neither retained nor returned by this feature.
An atomic heartbeat replaces any older category for the same session. Different
sessions remain independent, while the directory reports deduplicated device
categories only for unexpired entries. Logout removes every category for the
current session, including legacy fingerprint-only entries. Existing entries
remain online with an unknown device until their next heartbeat or expiry.

## Validation

```sh
docker compose run --rm --no-deps web python manage.py test apps.accounts.test_members_api apps.accounts.test_presence apps.accounts.test_devices apps.invitations --noinput
```

Frontend build, unit tests, and the optional browser regression check are
documented in `frontend/README.md`.
