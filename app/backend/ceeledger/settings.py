"""Django settings.

CEELEDGER_ENV selects the profile:
  dev (default)   DEBUG on, a throwaway secret key, SQLite
  test            same as dev, used by the test suite
  production      DEBUG off; CEELEDGER_SECRET_KEY and CEELEDGER_ALLOWED_HOSTS are required and the
                  HTTPS settings that `manage.py check --deploy` asks for are switched on

Secrets come only from the environment. Nothing secret is stored in this file.
"""
import base64
import hashlib
import os
from pathlib import Path

from django.core.exceptions import ImproperlyConfigured

BASE_DIR = Path(__file__).resolve().parent.parent
ENV = os.environ.get("CEELEDGER_ENV", "dev")
if ENV not in ("dev", "test", "production"):
    raise ImproperlyConfigured("CEELEDGER_ENV must be dev, test or production")
PROD = ENV == "production"

if PROD:
    SECRET_KEY = os.environ.get("CEELEDGER_SECRET_KEY", "")
    if len(SECRET_KEY) < 50:
        raise ImproperlyConfigured("CEELEDGER_SECRET_KEY must be set to a random string of at least 50 characters")
    ALLOWED_HOSTS = [h for h in os.environ.get("CEELEDGER_ALLOWED_HOSTS", "").split(",") if h]
    _railway = os.environ.get("RAILWAY_PUBLIC_DOMAIN", "")  # Railway fills this in for the service's public address
    if _railway:
        ALLOWED_HOSTS.append(_railway)
    if not ALLOWED_HOSTS:
        raise ImproperlyConfigured("CEELEDGER_ALLOWED_HOSTS must list the public host names, comma separated")
else:
    SECRET_KEY = "dev-only-not-a-secret-" + "x" * 40
    ALLOWED_HOSTS = ["localhost", "127.0.0.1", "testserver"]

DEBUG = not PROD

# Keys for encrypting phone numbers, authenticator secrets and tax IDs (see ledger/crypto.py).
_keys = [k.strip() for k in os.environ.get("CEELEDGER_FIELD_KEYS", "").split(",") if k.strip()]
if PROD and not _keys:
    raise ImproperlyConfigured("CEELEDGER_FIELD_KEYS must hold at least one Fernet key. Make one with: "
                               "python -c 'from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())'")
if not _keys:  # development only: derived from the throwaway secret key
    _keys = [base64.urlsafe_b64encode(hashlib.sha256(b"dev-field-key:" + SECRET_KEY.encode()).digest()).decode()]
FIELD_ENCRYPTION_KEYS = _keys

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "rest_framework",
    "ledger",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "ledger.middleware.SecurityHeaders",  # above WhiteNoise so the web app's own files carry the headers too
    "whitenoise.middleware.WhiteNoiseMiddleware",  # serves the built web app; harmless when there is no build
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "ledger.middleware.ApiGuard",
]

ROOT_URLCONF = "ceeledger.urls"
WSGI_APPLICATION = "ceeledger.wsgi.application"

TEMPLATES = [{
    "BACKEND": "django.template.backends.django.DjangoTemplates",
    "DIRS": [],
    "APP_DIRS": True,
    "OPTIONS": {"context_processors": [
        "django.template.context_processors.request",
        "django.contrib.auth.context_processors.auth",
        "django.contrib.messages.context_processors.messages",
    ]},
}]

def _database():
    """DATABASE_URL (postgres://user:pass@host:port/name) selects PostgreSQL; without it, SQLite."""
    url = os.environ.get("DATABASE_URL", "")
    if not url:
        if PROD:
            raise ImproperlyConfigured("DATABASE_URL must point at the PostgreSQL database in production")
        return {"ENGINE": "django.db.backends.sqlite3", "NAME": os.environ.get("CEELEDGER_DB", BASE_DIR / "db.sqlite3")}
    from urllib.parse import unquote, urlparse
    u = urlparse(url)
    if u.scheme not in ("postgres", "postgresql"):
        raise ImproperlyConfigured("DATABASE_URL must start with postgres:// or postgresql://")
    return {"ENGINE": "django.db.backends.postgresql", "NAME": unquote(u.path.lstrip("/")), "USER": unquote(u.username or ""),
            "PASSWORD": unquote(u.password or ""), "HOST": u.hostname or "", "PORT": str(u.port or 5432),
            "CONN_MAX_AGE": 60, "OPTIONS": {"sslmode": os.environ.get("CEELEDGER_DB_SSLMODE", "prefer")}}


DATABASES = {"default": _database()}

PASSWORD_HASHERS = [
    "django.contrib.auth.hashers.Argon2PasswordHasher",
    "django.contrib.auth.hashers.PBKDF2PasswordHasher",  # still reads old hashes; they are upgraded at next sign-in
]

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    # NIST SP 800-63B-4: length matters most, no composition rules, check against common passwords.
    # 15 is its minimum for a password used alone; anyone who signs in with a password only (no second step) is covered.
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator", "OPTIONS": {"min_length": 15}},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

if os.environ.get("CEELEDGER_BREACHED_PASSWORD_CHECK", "1" if PROD else "0") == "1":
    AUTH_PASSWORD_VALIDATORS.append({"NAME": "ledger.validators.BreachedPasswordValidator"})  # k-anonymity range lookup; fails open

LANGUAGE_CODE = "en-gb"
TIME_ZONE = "Africa/Lagos"  # dates are read in Lagos time
USE_I18N = True
USE_TZ = True
STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
WHITENOISE_ROOT = BASE_DIR / "web_dist"  # the Vite build, copied here by the Dockerfile; absent in development
WHITENOISE_INDEX_FILE = True
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": ["rest_framework.authentication.SessionAuthentication"],
    "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.IsAuthenticated"],
    "DEFAULT_RENDERER_CLASSES": ["rest_framework.renderers.JSONRenderer"],
    "DEFAULT_PARSER_CLASSES": ["rest_framework.parsers.JSONParser"],
    # A ceiling on everything, so one client cannot drain the server. Sign-in has its own tighter limits (views_security).
    "DEFAULT_THROTTLE_CLASSES": ["ledger.throttles.PerUser", "ledger.throttles.PerAddress"],
    "DEFAULT_THROTTLE_RATES": {"login": "10/min", "user": os.environ.get("CEELEDGER_RATE_USER", "300/min" if PROD else "100000/min"),
                               "address": os.environ.get("CEELEDGER_RATE_ADDRESS", "600/min" if PROD else "100000/min")},
    "COERCE_DECIMAL_TO_STRING": True,
}

if PROD:
    SECURE_SSL_REDIRECT = os.environ.get("CEELEDGER_SSL_REDIRECT", "1") == "1"
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https") if os.environ.get("CEELEDGER_BEHIND_PROXY") == "1" else None
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
    SECURE_HSTS_SECONDS = 31536000
    SECURE_HSTS_INCLUDE_SUBDOMAINS = True
    SECURE_HSTS_PRELOAD = True
    SECURE_CONTENT_TYPE_NOSNIFF = True
    SECURE_REFERRER_POLICY = "same-origin"
    X_FRAME_OPTIONS = "DENY"
    CSRF_TRUSTED_ORIGINS = [o for o in os.environ.get("CEELEDGER_TRUSTED_ORIGINS", "").split(",") if o]
    if os.environ.get("RAILWAY_PUBLIC_DOMAIN"):
        CSRF_TRUSTED_ORIGINS.append("https://" + os.environ["RAILWAY_PUBLIC_DOMAIN"])
else:
    # The Vite dev server (5173) and preview server (4173) forward /api to this server, so the browser's
    # origin is theirs. Without this, sign-in is refused by the CSRF origin check.
    CSRF_TRUSTED_ORIGINS = [f"http://{h}:{p}" for h in ("localhost", "127.0.0.1") for p in (5173, 4173)]
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = "Strict"   # OWASP session cheat sheet: Strict where the app allows it; the web app is same-site throughout
CSRF_COOKIE_SAMESITE = "Lax"
if PROD:
    SESSION_COOKIE_NAME = "__Host-sessionid"  # browsers then refuse it unless Secure, Path=/ and no Domain: no sibling-subdomain forgery
BEHIND_PROXY = os.environ.get("CEELEDGER_BEHIND_PROXY") == "1"
PROXY_HOPS = int(os.environ.get("CEELEDGER_PROXY_HOPS", "1"))   # proxies in front of us: Railway 1; Cloudflare then Railway 2

# Request size limits (OWASP API4, unrestricted resource consumption). Statement uploads are capped at 10 MB in statements.py.
DATA_UPLOAD_MAX_MEMORY_SIZE = 2 * 1024 * 1024
FILE_UPLOAD_MAX_MEMORY_SIZE = 2 * 1024 * 1024
DATA_UPLOAD_MAX_NUMBER_FIELDS = 200
# Old signing keys, so SECRET_KEY can be rotated without signing everyone out (Django deployment checklist).
SECRET_KEY_FALLBACKS = [k for k in os.environ.get("CEELEDGER_SECRET_KEY_FALLBACKS", "").split(",") if k]


# ── Sign-in security ──
SESSION_COOKIE_AGE = 8 * 60 * 60          # a session never lasts more than a working day
SESSION_IDLE_SECONDS = 30 * 60            # and ends after 30 quiet minutes (ledger.middleware.ApiGuard)
FRESH_AUTH_SECONDS = 10 * 60              # sensitive actions need a password check within this window

# Retention and response targets (see docs/compliance-controls.md). Whole days.
def _days(name, default, low, high):
    raw = os.environ.get(name, str(default))
    try:
        v = int(raw)
    except ValueError:
        raise ImproperlyConfigured("%s must be a whole number of days" % name)
    if not low <= v <= high:
        raise ImproperlyConfigured("%s must be between %d and %d days" % (name, low, high))
    return v


# Sign-in and security history. The privacy notice says 12 months. Raise it only after counsel advises that the
# Cybercrimes Act's two-year duty for service providers applies, and change the notice first.
SECURITY_LOG_DAYS = _days("CEELEDGER_SECURITY_LOG_DAYS", 366, 30, 3 * 366)
# Our own target for answering a request about personal data. The Act sets no number of days.
DATA_REQUEST_REPLY_DAYS = _days("CEELEDGER_DATA_REQUEST_REPLY_DAYS", 30, 1, 90)
SECURE_REFERRER_POLICY = "no-referrer"
SECURITY_GATE = os.environ.get("CEELEDGER_SECURITY_GATE", "1") == "1"        # block the API until required setup is done
REQUIRE_MFA_FOR_ACCOUNTANTS = os.environ.get("CEELEDGER_REQUIRE_MFA", "1") == "1"
REQUIRE_MFA_FOR_STAFF = os.environ.get("CEELEDGER_REQUIRE_MFA_FOR_STAFF", "1") == "1"  # staff tools reach everyone's data
REQUIRE_PHONE_FOR_ACCOUNTANTS = os.environ.get("CEELEDGER_REQUIRE_PHONE", "1") == "1"

SMS_BACKEND = os.environ.get("CEELEDGER_SMS_BACKEND", "disabled" if PROD else "console")
if PROD and SMS_BACKEND == "console":
    raise ImproperlyConfigured("The console SMS backend writes codes to the log. It is for development only.")

if PROD:
    EMAIL_HOST = os.environ.get("CEELEDGER_EMAIL_HOST", "")
    EMAIL_BACKEND = "django.core.mail.backends.smtp.EmailBackend" if EMAIL_HOST else "django.core.mail.backends.dummy.EmailBackend"
    EMAIL_PORT = int(os.environ.get("CEELEDGER_EMAIL_PORT", "587"))
    EMAIL_HOST_USER = os.environ.get("CEELEDGER_EMAIL_USER", "")
    EMAIL_HOST_PASSWORD = os.environ.get("CEELEDGER_EMAIL_PASSWORD", "")
    EMAIL_USE_TLS = os.environ.get("CEELEDGER_EMAIL_TLS", "1") == "1"
    # Throttling counters and lockouts must be shared by every worker process, so they live in the database.
    CACHES = {"default": {"BACKEND": "django.core.cache.backends.db.DatabaseCache", "LOCATION": "ceeledger_cache"}}
else:
    EMAIL_BACKEND = "django.core.mail.backends.console.EmailBackend"
APP_URL = os.environ.get("CEELEDGER_APP_URL", ("https://" + os.environ["RAILWAY_PUBLIC_DOMAIN"]) if PROD and os.environ.get("RAILWAY_PUBLIC_DOMAIN") else "" if PROD else "http://localhost:5173")  # the address put in invitation emails
DEFAULT_FROM_EMAIL = os.environ.get("CEELEDGER_FROM_EMAIL", "Cee Ledger <no-reply@localhost>")

LOGGING = {  # no request bodies, no codes (the console SMS sender is the one development exception)
    "version": 1, "disable_existing_loggers": False,
    "handlers": {"console": {"class": "logging.StreamHandler"}},
    "root": {"handlers": ["console"], "level": "WARNING"},
}
