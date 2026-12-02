"""Configuración para pruebas automatizadas.

Por defecto usa SQLite en memoria (rápido, sin servicios externos). En CI se
ejecutan contra PostgreSQL 16 definiendo TEST_DB=postgres.
"""

import os

from .settings import *  # noqa: F403

if os.environ.get("TEST_DB", "sqlite") == "sqlite":
    DATABASES = {"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": ":memory:"}}

CHANNEL_LAYERS = {"default": {"BACKEND": "channels.layers.InMemoryChannelLayer"}}
PASSWORD_HASHERS = ["django.contrib.auth.hashers.PBKDF2PasswordHasher"]
STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
}
