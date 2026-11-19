# Interface translations

English is the source language and the only enabled language for now. Keep
application source strings in English. React uses `frontend/src/messages.js` as
the plain JavaScript gettext catalog source; JSX imports those messages. Use
Django's `translate` / `blocktranslate` tags for server template text. Do not
interpolate JavaScript values before translating; use named placeholders and
render through React, never raw HTML.

To add a language, install GNU gettext in your development environment, add the
language to `LANGUAGES`, and run these commands from the repository root:

```sh
python manage.py makemessages -l de --ignore=.venv --ignore=.git --ignore=node_modules --ignore=static
python manage.py makemessages -d djangojs -l de --ignore=.venv --ignore=.git --ignore=node_modules --ignore=static
python manage.py compilemessages --ignore=.venv --ignore=.git --ignore=node_modules
```

Translate the generated `.po` files under `locale/<language>/LC_MESSAGES/`.
Translated content belongs in catalogs rather than application source files.
`LocaleMiddleware` selects enabled languages, and `/jsi18n/` serves the JavaScript
catalog. Deploy compiled `.mo` files with the application. A browser translation
editor such as Rosetta can be added later if translators need that workflow.

# Login security

Login and logout use same-origin requests with CSRF protection. Login rotates
the session and CSRF token; logout invalidates the session. Authentication errors
do not distinguish missing, inactive, or unverified accounts. Credentials are
never stored in browser storage, and the form explicitly uses POST even if
JavaScript fails. Account pages disable caching and use a restrictive CSP.

Before public deployment, configure HTTPS, disable DEBUG, set ALLOWED_HOSTS,
enable SESSION_COOKIE_SECURE and CSRF_COOKIE_SECURE, and enforce HTTPS at the
application or trusted reverse proxy. Keep the session cookie HttpOnly and
SameSite protections enabled. The existing DRF IP throttle is a basic usage
limit, not comprehensive brute-force protection. Configure a shared cache and
deployment-level rate limiting before running multiple web workers publicly.
