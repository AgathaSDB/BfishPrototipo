"""Configuración Django del Sistema Automatizado de Control de Calidad Bfish.

Todos los parámetros sensibles se leen desde variables de entorno
(ISO/IEC 27001:2022, control A.8.24: credenciales fuera del código).
"""

import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent


def env_bool(nombre: str, defecto: bool = False) -> bool:
    """Lee una variable de entorno booleana."""
    valor = os.environ.get(nombre)
    if valor is None:
        return defecto
    return valor.strip().lower() in {"1", "true", "yes", "si", "sí", "on"}


def env_list(nombre: str, defecto: str = "") -> list[str]:
    """Lee una variable de entorno separada por comas."""
    return [v.strip() for v in os.environ.get(nombre, defecto).split(",") if v.strip()]


SECRET_KEY = os.environ.get("DJANGO_SECRET_KEY", "solo-desarrollo-cambiar-en-produccion-bfish")
DEBUG = env_bool("DJANGO_DEBUG", False)
ALLOWED_HOSTS = env_list("DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1,192.168.10.10")
CSRF_TRUSTED_ORIGINS = env_list(
    "DJANGO_CSRF_TRUSTED_ORIGINS",
    "https://localhost,https://127.0.0.1,https://192.168.10.10,http://localhost:8000",
)

INSTALLED_APPS = [
    "daphne",
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "rest_framework",
    "channels",
    "calidad",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "bfish.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
                "calidad.context_processors.sistema",
            ],
        },
    },
]

WSGI_APPLICATION = "bfish.wsgi.application"
ASGI_APPLICATION = "bfish.asgi.application"

# --- Persistencia (PostgreSQL 16; SQLite solo para pruebas/desarrollo rápido) ---
if os.environ.get("DB_ENGINE", "postgres").lower() == "sqlite":
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.sqlite3",
            "NAME": BASE_DIR / "db.sqlite3",
        }
    }
else:
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.postgresql",
            "NAME": os.environ.get("POSTGRES_DB", "bfish"),
            "USER": os.environ.get("POSTGRES_USER", "bfish"),
            "PASSWORD": os.environ.get("POSTGRES_PASSWORD", "bfish"),
            "HOST": os.environ.get("POSTGRES_HOST", "localhost"),
            "PORT": os.environ.get("POSTGRES_PORT", "5432"),
            "CONN_MAX_AGE": 60,
            "OPTIONS": {"connect_timeout": 3},
        }
    }

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# --- Usuarios y autenticación (ISO 27001 A.5.15, A.8.2, A.8.5) ---
AUTH_USER_MODEL = "calidad.UsuarioRoles"
PASSWORD_HASHERS = [
    "django.contrib.auth.hashers.PBKDF2PasswordHasher",
    "django.contrib.auth.hashers.PBKDF2SHA1PasswordHasher",
]
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator", "OPTIONS": {"min_length": 8}},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]
LOGIN_URL = "login"
LOGIN_REDIRECT_URL = "dashboard"
LOGOUT_REDIRECT_URL = "login"

# Expiración automática de sesiones inactivas en terminales de planta.
SESSION_COOKIE_AGE = int(os.environ.get("SESION_INACTIVIDAD_SEGUNDOS", "900"))
SESSION_SAVE_EVERY_REQUEST = True
SESSION_EXPIRE_AT_BROWSER_CLOSE = True
SESSION_COOKIE_HTTPONLY = True

# HTTPS/TLS en tránsito (A.8.24) cuando se publica detrás de Nginx con TLS.
USAR_HTTPS = env_bool("DJANGO_USAR_HTTPS", False)
if USAR_HTTPS:
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True

# --- Internacionalización ---
LANGUAGE_CODE = "es-cl"
TIME_ZONE = "America/Santiago"
USE_I18N = True
USE_TZ = True

# --- Archivos estáticos ---
STATIC_URL = "/static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
STATICFILES_DIRS = [BASE_DIR / "static"]

# --- Evidencias de defectos (fotogramas JPEG) ---
# No se publican como archivos estáticos: se sirven con una vista que exige
# sesión iniciada (ISO/IEC 27001, A.5.15).
MEDIA_ROOT = Path(os.environ.get("MEDIA_DIR", BASE_DIR / "media"))
MEDIA_URL = "/media/"

# --- Django REST Framework ---
REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": [
        "rest_framework.authentication.SessionAuthentication",
    ],
    "DEFAULT_PERMISSION_CLASSES": [
        "rest_framework.permissions.IsAuthenticated",
    ],
}

# --- Django Channels (WebSockets I_Alertas_TiempoReal) ---
REDIS_URL = os.environ.get("REDIS_URL", "")
if REDIS_URL:
    CHANNEL_LAYERS = {
        "default": {
            "BACKEND": "channels_redis.core.RedisChannelLayer",
            "CONFIG": {"hosts": [REDIS_URL]},
        }
    }
else:
    # Solo válido si ingesta y web corren en el mismo proceso (modo local HTTP).
    CHANNEL_LAYERS = {"default": {"BACKEND": "channels.layers.InMemoryChannelLayer"}}

# --- Parámetros propios del sistema Bfish ---
BFISH = {
    # Secreto compartido entre el motor de visión y el backend.
    "INGESTA_TOKEN": os.environ.get("INGESTA_TOKEN", "token-desarrollo-bfish"),
    "INGESTA_TCP_HOST": os.environ.get("INGESTA_TCP_HOST", "0.0.0.0"),
    "INGESTA_TCP_PUERTO": int(os.environ.get("INGESTA_TCP_PUERTO", "9500")),
    # Buffer local en disco ante caídas transitorias de PostgreSQL (RPO ≈ 0).
    "BUFFER_DIR": Path(os.environ.get("BUFFER_DIR", BASE_DIR / "buffer")),
    # URL pública del streaming MJPEG generado por el motor de visión.
    "STREAM_URL": os.environ.get("STREAM_URL", "/stream/"),
    "LOG_DIR": Path(os.environ.get("LOG_DIR", BASE_DIR / "logs")),
    # Tamaño máximo de cada imagen de evidencia recibida del motor (bytes).
    "EVIDENCIA_MAX_BYTES": int(os.environ.get("EVIDENCIA_MAX_BYTES", "3000000")),
    # Resultado de la última evaluación del modelo (KPI 1), escrito por evaluar.py.
    "METRICAS_MODELO": Path(
        os.environ.get("METRICAS_MODELO", BASE_DIR.parent / "vision" / "modelos" / "metricas.json")
    ),
    # Tránsito de la pieza entre la cámara y el operario (1,5 m a 0,5 m/s).
    "TRANSITO_MS": int(os.environ.get("TRANSITO_MS", "3000")),
    # Intervalo de polling de respaldo si cae el WebSocket (ms).
    "POLLING_MS": int(os.environ.get("POLLING_MS", "1000")),
}

BFISH["LOG_DIR"].mkdir(parents=True, exist_ok=True)

# --- Registros (A.8.15 Registro de eventos) ---
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {
        "simple": {"format": "%(asctime)s %(levelname)s %(name)s %(message)s"},
        "csv": {"format": "%(message)s"},
    },
    "handlers": {
        "consola": {"class": "logging.StreamHandler", "formatter": "simple"},
        "auditoria": {
            "class": "logging.handlers.RotatingFileHandler",
            "filename": BFISH["LOG_DIR"] / "auditoria.log",
            "maxBytes": 5_000_000,
            "backupCount": 10,
            "formatter": "simple",
        },
        "latencia": {
            "class": "logging.handlers.RotatingFileHandler",
            "filename": BFISH["LOG_DIR"] / "latencias.csv",
            "maxBytes": 5_000_000,
            "backupCount": 5,
            "formatter": "csv",
        },
    },
    "loggers": {
        "bfish": {"handlers": ["consola"], "level": "INFO"},
        "bfish.auditoria": {
            "handlers": ["consola", "auditoria"],
            "level": "INFO",
            "propagate": False,
        },
        "bfish.latencia": {"handlers": ["latencia"], "level": "INFO", "propagate": False},
    },
}
