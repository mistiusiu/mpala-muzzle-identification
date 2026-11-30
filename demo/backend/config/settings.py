"""MPALA live demo settings. Every deployment knob is an environment variable (see demo/.env.example)."""

import os
from pathlib import Path

from django.core.exceptions import ImproperlyConfigured
from django.templatetags.static import static
from django.urls import reverse_lazy
from django.utils.translation import gettext_lazy as _

BASE_DIR = Path(__file__).resolve().parent.parent  # demo/backend (or /app in the image)
REPO_DIR = BASE_DIR.parent.parent


def env_bool(name: str, default: bool = False) -> bool:
    return os.environ.get(name, str(default)).strip().lower() in {"1", "true", "yes", "on"}


def env_list(name: str, default: str = "") -> list[str]:
    return [v.strip() for v in os.environ.get(name, default).split(",") if v.strip()]


DEBUG = env_bool("DJANGO_DEBUG")
SECRET_KEY = os.environ.get("DJANGO_SECRET_KEY") or ("insecure-dev-key" if DEBUG else "")
if not SECRET_KEY:
    raise ImproperlyConfigured("Set DJANGO_SECRET_KEY (or DJANGO_DEBUG=true for local development).")

ALLOWED_HOSTS = env_list("DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1,[::1]")
CSRF_TRUSTED_ORIGINS = env_list("CSRF_TRUSTED_ORIGINS", "http://localhost:8000,http://127.0.0.1:8000")
if env_bool("DJANGO_BEHIND_HTTPS_PROXY"):
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
    SESSION_COOKIE_SECURE = CSRF_COOKIE_SECURE = True

INSTALLED_APPS = [
    "unfold",  # before django.contrib.admin
    "unfold.contrib.filters",
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "muzzles",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"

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
            ],
        },
    },
]

# ---------------------------------------------------------------- storage
# Everything that changes at run time (database, uploads, downloaded weights) lives under one
# directory, a volume in the container.
DATA_DIR = Path(os.environ.get("MPALA_DATA_DIR", BASE_DIR / ".data"))
DATA_DIR.mkdir(parents=True, exist_ok=True)
DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": DATA_DIR / "db.sqlite3",
        "OPTIONS": {"timeout": 20, "transaction_mode": "IMMEDIATE"},
    }
}
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

MEDIA_ROOT = DATA_DIR / "media"
MEDIA_URL = "/media/"

STATIC_URL = "/static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
# The built single-page app (Vite writes it with base /static/, assets under app/).
FRONTEND_DIST = Path(os.environ.get("MPALA_FRONTEND_DIST", BASE_DIR.parent / "frontend" / "dist"))
STATICFILES_DIRS = [FRONTEND_DIST] if FRONTEND_DIST.is_dir() else []
STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {"BACKEND": "whitenoise.storage.CompressedStaticFilesStorage"},
}
# Vite already fingerprints its bundles (index-3f9a1c2b.js), so they can be cached for a year.
WHITENOISE_IMMUTABLE_FILE_TEST = r"^.+/app/.+-[A-Za-z0-9_-]{8,}\.(?:js|css|woff2?)$"

MAX_UPLOAD_MB = int(os.environ.get("MPALA_MAX_UPLOAD_MB", "40"))
DATA_UPLOAD_MAX_NUMBER_FILES = 12
FILE_UPLOAD_MAX_MEMORY_SIZE = 5 * 1024 * 1024  # bigger photographs spool to a temporary file

# ---------------------------------------------------------------- the model
# Directories searched for the weights, first match wins: baked into the image, fetched into the
# data volume at start-up, or the notebook's local bundle when running from the repo.
WEIGHTS_DIRS = [
    Path(p)
    for p in os.environ.get(
        "MPALA_WEIGHTS_DIRS",
        os.pathsep.join(["/opt/mpala/weights", str(DATA_DIR / "weights"), str(REPO_DIR / "models" / "deploy")]),
    ).split(os.pathsep)
    if p
]
# Where fetch_weights copies from before trying Google Drive (a bind mount in the container).
WEIGHTS_SOURCES = [Path(p) for p in os.environ.get("MPALA_WEIGHTS_SRC", "/weights-src").split(os.pathsep) if p]
# "strict" = FPIR 1% on the validation animals (the deployed setting), "balanced", or a number.
MATCH_THRESHOLD = os.environ.get("MPALA_THRESHOLD", "strict")
# Optional folder of field photographs, one sub-folder per animal_id, offered as samples in the UI.
SAMPLES_DIR = Path(p) if (p := os.environ.get("MPALA_SAMPLES_DIR")) else None

# ---------------------------------------------------------------- the rest
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
]
LANGUAGE_CODE = "en-gb"
TIME_ZONE = "Africa/Nairobi"
USE_I18N = True
USE_TZ = True

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "handlers": {"console": {"class": "logging.StreamHandler"}},
    "root": {"handlers": ["console"], "level": "INFO"},
}

UNFOLD = {
    "SITE_TITLE": "MPALA Muzzle ID",
    "SITE_HEADER": "MPALA Muzzle ID",
    "SITE_SUBHEADER": "Live demo console",
    "SITE_URL": "/",
    "SITE_SYMBOL": "fingerprint",
    "SITE_FAVICONS": [{"rel": "icon", "type": "image/svg+xml", "href": lambda request: static("favicon.svg")}],
    "SHOW_HISTORY": True,
    "SHOW_VIEW_ON_SITE": False,
    "DASHBOARD_CALLBACK": "muzzles.dashboard.dashboard_callback",
    "COLORS": {
        # Sazara teal (#0D9488) as the primary scale
        "primary": {
            "50": "oklch(98.4% 0.014 180.72)",
            "100": "oklch(95.3% 0.051 180.801)",
            "200": "oklch(91% 0.096 180.426)",
            "300": "oklch(85.5% 0.138 181.071)",
            "400": "oklch(77.7% 0.152 181.912)",
            "500": "oklch(70.4% 0.14 182.503)",
            "600": "oklch(60% 0.118 184.704)",
            "700": "oklch(51.1% 0.096 186.391)",
            "800": "oklch(43.7% 0.078 188.216)",
            "900": "oklch(38.6% 0.063 188.416)",
            "950": "oklch(27.7% 0.046 192.524)",
        },
    },
    "SIDEBAR": {
        "show_search": True,
        "show_all_applications": False,
        "navigation": [
            {
                "title": _("Herd database"),
                "separator": True,
                "items": [
                    {"title": _("Dashboard"), "icon": "dashboard", "link": reverse_lazy("admin:index")},
                    {"title": _("Cows"), "icon": "pets", "link": reverse_lazy("admin:muzzles_cow_changelist")},
                    {
                        "title": _("Enrolment photographs"),
                        "icon": "photo_library",
                        "link": reverse_lazy("admin:muzzles_muzzlephoto_changelist"),
                    },
                ],
            },
            {
                "title": _("Demo activity"),
                "separator": True,
                "items": [
                    {
                        "title": _("Detections and identifications"),
                        "icon": "manage_search",
                        "link": reverse_lazy("admin:muzzles_attempt_changelist"),
                    },
                ],
            },
            {
                "title": _("Access"),
                "separator": True,
                "items": [
                    {"title": _("Users"), "icon": "person", "link": reverse_lazy("admin:auth_user_changelist")},
                    {"title": _("Groups"), "icon": "group", "link": reverse_lazy("admin:auth_group_changelist")},
                ],
            },
        ],
    },
}
