# OmniDesk frontend

React renders the login, account, and organization admin pages. Tailwind CSS is
compiled by its Vite plugin. Django owns page routing and authorization and serves
the content-hashed build assets on the same origin as the API. No browser token
storage, CORS relaxation, inline scripts, or separate frontend login is needed.

## Local development

Use Node.js 22.12+ (or Node.js 24) and run:

```sh
cd frontend
npm ci
npm run build
npm test
npm run watch
```

On Windows PowerShell, use `npm.cmd` if execution policy blocks `npm.ps1`.
Keep the watch command running while editing and reload the browser after a
build. Open the Django page at `http://localhost:8001/login/` or `/dashboard/`.
Vite's watch build deliberately avoids a separate development origin so that the
same strict CSP, CSRF, and session protections apply during development.

`docker compose up --build` builds the standalone web image and starts the
frontend watch service for local bind-mounted development. The frontend service
has an isolated Linux node_modules volume and the web service waits for a ready
build. The multi-stage Dockerfile includes the compiled assets for standalone
images. Production hosting must serve Django's static files as usual.

If Docker Hub is unavailable, build with the official images hosted on Amazon
ECR Public instead:

```sh
docker compose build --build-arg NODE_IMAGE=public.ecr.aws/docker/library/node:22-alpine --build-arg PYTHON_IMAGE=public.ecr.aws/docker/library/python:3.13-slim web
```

Set `NODE_IMAGE=public.ecr.aws/docker/library/node:22-alpine` in your local shell
or ignored root `.env` before starting Compose to use the same image for the
frontend watch service and image build. `PYTHON_IMAGE` can likewise select the
official Python image from ECR when Docker Hub is unavailable.

Generated bundles and node_modules are ignored by Git. Run the frontend build
before Django page tests or `collectstatic` when working outside Docker.

## Structure

- `src/pages/`: Login, Account, Dashboard.
- `src/components/`: shared UI, invitation table, accessible native dialog.
- `src/hooks/`: account fetching and invitation state, with request cancellation.
- `src/components/Members.jsx`: the organization directory with its own
  pagination, loading/error states, last sign-in timestamps, and access settings.
- `src/components/MemberDialog.jsx`: role and activation changes with confirmation,
  actionable validation, and safe navigation after changing one's own access.
- `src/components/PresenceProvider.jsx` and `src/presence.js`: session-authenticated
  heartbeats with cleanup on logout and no overlapping requests. The Members
  table polls while visible and shows availability separately from account status.
- `src/api.js`: same-origin requests and fresh CSRF tokens for every mutation.
- `src/messages.js`: English source strings and Django gettext hooks.
- `src/styles.css`: Tailwind theme, utilities, and shared component styles.

Templates only provide a mount element, static asset URLs, and safe JSON page
configuration. Server authorization remains in `apps/accounts/pages.py` and API
permissions; client-side visibility never grants access.

## Validation

```sh
npm test
npm run build
docker compose run --rm web python manage.py test --noinput
```

An optional real-browser check covers login, invitations, cancellation, pagination,
failure states, member access, and mobile overflow using a separate SQLite test
database and in-memory emails:

```sh
python -m pip install playwright
python frontend/tests/browser_smoke.py
```

On Windows it uses installed Microsoft Edge. On Linux, first run
`python -m playwright install chromium`. Screenshots are written to the operating
system's temporary directory. Browser tooling is optional and is not a runtime
dependency of the app.

Translation instructions are in `locale/README.md`. Source text remains English;
translations belong in catalogs. React escapes dynamic text by default; do not
use `dangerouslySetInnerHTML` for account or invitation data.
