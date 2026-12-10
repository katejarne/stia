"""Django settings for the emotion-image explorer.

This is a local, read-only browser for the database built by `uv run build-db`.
It is configured for development on your own machine, not for public hosting.
"""

import os
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[3]
DATA_DIR = PROJECT_ROOT / "data"
DB_PATH = DATA_DIR / "emotion_images.db"
THUMB_DIR = DATA_DIR / ".thumbs"  # cached thumbnails, safe to delete

# Development defaults. Override with environment variables if you ever deploy this.
SECRET_KEY = os.environ.get("DJANGO_SECRET_KEY", "dev-only-not-secret")
DEBUG = os.environ.get("DJANGO_DEBUG", "1") == "1"
ALLOWED_HOSTS = ["localhost", "127.0.0.1"]

# No auth/admin/sessions: the explorer only reads, so it needs no tables of its own.
INSTALLED_APPS = [
    "django.contrib.staticfiles",
    "applied_ai.webapp.explorer",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "applied_ai.webapp.urls"
WSGI_APPLICATION = "applied_ai.webapp.wsgi.application"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {"context_processors": [
            "django.template.context_processors.request",
            "applied_ai.webapp.explorer.context_processors.explorer",
        ]},
    }
]

# The database is opened READ-ONLY (mode=ro): the explorer can never modify it.
# Rebuild it with `uv run build-db`, never through Django (no migrations).
DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": f"file:{DB_PATH}?mode=ro",
        "OPTIONS": {"uri": True},
    }
}

DEFAULT_AUTO_FIELD = "django.db.models.AutoField"
USE_TZ = False
STATIC_URL = "static/"
