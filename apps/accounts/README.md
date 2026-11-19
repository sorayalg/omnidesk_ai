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
      "last_login": null
    }
  ]
}
```

Pages contain at most 50 accounts, ordered by last name, first name, and primary
key. Request another page with `?page=2`; an invalid page returns `404`.
`POST`, `PUT`, `PATCH`, and `DELETE` are unsupported.

- `role`: `admin`, `manager`, or `agent`.
- `status`: `unverified` when email is unverified; otherwise `active` or `inactive`
  based on the account activation flag. This is account status, not online presence.
- `last_login`: the latest successful Django login as an ISO 8601 timestamp, or
  `null` when there has been none. It does not measure working hours or logout
  time. The React directory displays timestamps in the browser's local timezone.

Password hashes, verification tokens, permissions, and internal account fields
are excluded from both the query projection and response schema.

The Team page has separate Members and Team invitations tables, each with its
own pagination and Refresh action. Member queries run only while Team is open,
abort on navigation, and hide protected results if access is revoked. Accepted
invitations appear in Members after refreshing the directory.

## Validation

```sh
docker compose run --rm --no-deps web python manage.py test apps.accounts.test_members_api apps.invitations --noinput
```

Frontend build, unit tests, and the optional browser regression check are
documented in `frontend/README.md`.
