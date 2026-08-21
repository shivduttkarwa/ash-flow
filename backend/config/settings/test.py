"""Test settings.

The suite runs against PostgreSQL when TEST_DATABASE_URL is provided (CI, docker) and
against an in-memory SQLite database otherwise, so `manage.py test` works on a laptop
with no services running. Every query the application issues is portable across both.
"""

import environ

from .base import *  # noqa: F403
from .base import BASE_DIR, env  # noqa: F401

DEBUG = False
ALLOWED_HOSTS = ["*", "testserver"]

_test_db = env("TEST_DATABASE_URL", default="")
if _test_db:
    DATABASES = {"default": environ.Env.db_url_config(_test_db)}
else:
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.sqlite3",
            "NAME": ":memory:",
            "TEST": {"NAME": ":memory:"},
        }
    }
DATABASES["default"]["ATOMIC_REQUESTS"] = False

CACHES = {
    "default": {
        "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
        "LOCATION": "ashflow-tests",
    }
}

PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]

CELERY_TASK_ALWAYS_EAGER = True
CELERY_TASK_EAGER_PROPAGATES = True

EMAIL_BACKEND = "django.core.mail.backends.locmem.EmailBackend"
SMS_PROVIDER = "memory"

MEDIA_ROOT = BASE_DIR / "test-media"
STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.InMemoryStorage"},
    "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
}

# The document service is exercised against a fake S3 client in tests.
AWS_ACCESS_KEY_ID = "test-key"
AWS_SECRET_ACCESS_KEY = "test-secret"  # noqa: S105 - not a real credential
AWS_STORAGE_BUCKET_NAME = "test-bucket"
AWS_S3_ENDPOINT_URL = None
AWS_S3_PUBLIC_ENDPOINT_URL = None

EXPOSE_OTP_IN_RESPONSE = False

LOGGING["root"]["level"] = "CRITICAL"  # noqa: F405
LOGGING["loggers"]["ashflow"]["level"] = "CRITICAL"  # noqa: F405
