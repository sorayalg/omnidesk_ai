# Organization subscriptions

Each organization has at most one current subscription record. No record means
no workspace entitlement. Payment and renewal history are outside this module's
current scope; this record is not a payment ledger.

Access requires `status=active` and `starts_at <= now < ends_at`, as well as an
active organization and a verified, active user. Expiration is checked on every
workspace request and does not depend on a scheduler. `canceled` revokes access
immediately; cancellation at the end of a paid period is not implemented yet.

New signups create an administratively active organization with no subscription.
Email verification never grants or changes a subscription. Existing inactive
organizations remain inactive; no data migration guesses whether they were
suspended or awaiting purchase.

For development, create a Subscription from the Django shell using an existing
organization and timezone-aware start/end dates. There is no public grant API.
Do not use a client payment-success redirect to grant an entitlement.

Run checks in Docker:

```sh
python manage.py makemigrations --check --dry-run
python manage.py test apps.accounts apps.organizations apps.subscriptions
```

Account/billing endpoints must explicitly declare their account-level permissions.
Workspace permission checks do not replace organization-scoped querysets or
role/object permissions on individual resources.
