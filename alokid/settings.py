"""AloKid local. No requiere servicios ni credenciales externos."""
import os
import secrets
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent


def local_key():
    path = BASE_DIR / ".private-key"
    if not path.exists():
        try:
            with os.fdopen(os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600), "w") as f:
                f.write(secrets.token_urlsafe(64))
        except FileExistsError:
            pass
    return path.read_text().strip()


SECRET_KEY = os.environ.get("ALOKID_SECRET_KEY") or local_key()
DEBUG = False
DEMO_MODE = os.getenv("ALOKID_DEMO", "0") == "1"
COMMISSION_PERCENT = int(os.getenv("ALOKID_COMMISSION", "15"))
if not 0 <= COMMISSION_PERCENT <= 100:
    raise ValueError("ALOKID_COMMISSION debe estar entre 0 y 100.")
PIN_MAX_ATTEMPTS = 5
PIN_TTL_MINUTES = 10
ALLOWED_HOSTS = ["localhost", "127.0.0.1", "[::1]"]
ALLOWED_HOSTS += [h.strip() for h in os.getenv("ALOKID_HOSTS", "").split(",") if h.strip()]
CSRF_TRUSTED_ORIGINS = [f"https://{host}" for host in ALLOWED_HOSTS]
CSRF_COOKIE_HTTPONLY = True
SESSION_COOKIE_HTTPONLY = True
INSTALLED_APPS = [
    "django.contrib.auth", "django.contrib.contenttypes", "django.contrib.sessions",
    "django.contrib.messages", "django.contrib.staticfiles", "care",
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
ROOT_URLCONF = "alokid.urls"
TEMPLATES = [{
    "BACKEND": "django.template.backends.django.DjangoTemplates",
    "DIRS": [],
    "APP_DIRS": True,
    "OPTIONS": {"context_processors": [
        "django.template.context_processors.request",
        "django.contrib.auth.context_processors.auth",
        "django.contrib.messages.context_processors.messages",
        "care.context.navigation",
    ]},
}]
WSGI_APPLICATION = "alokid.wsgi.application"
DATABASES = {"default": {
    "ENGINE": "django.db.backends.sqlite3",
    "NAME": os.getenv("ALOKID_DB") or BASE_DIR / "db.sqlite3",
    # Serializar antes de leer el horario dentro de atomic() en SQLite.
    "OPTIONS": {"transaction_mode": "IMMEDIATE", "timeout": 25},
    "TEST": {"NAME": BASE_DIR / f".test-{os.getpid()}.sqlite3"},
}}
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": f"django.contrib.auth.password_validation.{name}"}
    for name in ("UserAttributeSimilarityValidator", "MinimumLengthValidator",
                 "CommonPasswordValidator", "NumericPasswordValidator")
]
LANGUAGE_CODE = "es-cl"
TIME_ZONE = "America/Santiago"
USE_I18N = True
USE_TZ = True
STATIC_URL = "/static/"
WHITENOISE_USE_FINDERS = True
WHITENOISE_AUTOREFRESH = True
MEDIA_ROOT = Path(os.getenv("ALOKID_PRIVATE") or BASE_DIR / "private")
# No hay ruta estática que publique MEDIA_ROOT.
FILE_UPLOAD_PERMISSIONS = 0o600
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
LOGIN_URL = "login"
LOGIN_REDIRECT_URL = "home"
LOGOUT_REDIRECT_URL = "home"
