"""Isolated local tests: python manage.py test --settings=config.test_settings."""

import os

os.environ.setdefault("DJANGO_SECRET_KEY", "local-tests-only-not-for-deployment")

from .settings import *  # noqa: F403,E402

DATABASES = {"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": ":memory:"}}
EMAIL_BACKEND = "django.core.mail.backends.locmem.EmailBackend"
