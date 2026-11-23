"""Isolated local tests: python manage.py test --settings=config.test_settings."""

import os

os.environ.setdefault("DJANGO_SECRET_KEY", "local-tests-only-not-for-deployment")

from .settings import *  # noqa: F403,E402

DATABASES = {"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": ":memory:"}}
EMAIL_BACKEND = "django.core.mail.backends.locmem.EmailBackend"
# Local browser tests do not depend on a Docker-only Redis hostname. Real Redis
# integration tests run with config.settings inside Compose.
PRESENCE_REDIS_URL = "redis://127.0.0.1:1/15"
