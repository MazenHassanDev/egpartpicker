import os
from pathlib import Path

from django.core.exceptions import ImproperlyConfigured
from psycopg import ProgrammingError
from psycopg.conninfo import conninfo_to_dict

from compatibility import Limits

BASE_DIR = Path(__file__).resolve().parent.parent

SECRET_KEY = os.environ["DJANGO_SECRET_KEY"]
DEBUG = os.environ.get("DJANGO_DEBUG") == "1"
ALLOWED_HOSTS = os.environ.get("DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1").split(",")
if render_host := os.environ.get("RENDER_EXTERNAL_HOSTNAME"):  # Render sets it.
    ALLOWED_HOSTS.append(render_host)

# Anything but local development and tests is treated as the live site, so that forgetting a
# setting cannot make it less safe.
if not DEBUG:
    if len(SECRET_KEY) < 50:
        raise ImproperlyConfigured("DJANGO_SECRET_KEY must have at least 50 random characters.")
    if any(host.strip().startswith("*") for host in ALLOWED_HOSTS):
        raise ImproperlyConfigured("DJANGO_ALLOWED_HOSTS must name the site's own addresses.")
    # The host ends HTTPS in front of this server, and says so in this header.
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
    SECURE_SSL_REDIRECT = True
    SECURE_HSTS_SECONDS = 365 * 24 * 60 * 60
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "catalog",
    "crawl",
    "backups",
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

if not DEBUG:
    # Serves the admin's own styles and scripts, which runserver does in local development.
    MIDDLEWARE.insert(1, "whitenoise.middleware.WhiteNoiseMiddleware")

ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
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

DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": os.environ.get("POSTGRES_DB", "egpartpicker"),
        "USER": os.environ.get("POSTGRES_USER", "egpartpicker"),
        "PASSWORD": os.environ.get("POSTGRES_PASSWORD", ""),
        "HOST": os.environ.get("POSTGRES_HOST", "localhost"),
        "PORT": os.environ.get("POSTGRES_PORT", "5432"),
    }
}

# The address of a database reached over the internet. It replaces the settings above.
if database_url := os.environ.get("DATABASE_URL"):
    try:
        address = conninfo_to_dict(database_url)
    except ProgrammingError:
        # Without the cause, which could show the password.
        raise ImproperlyConfigured("DATABASE_URL is not a PostgreSQL address.") from None
    DATABASES["default"] |= {
        "NAME": address.pop("dbname", ""),
        "USER": address.pop("user", ""),
        "PASSWORD": address.pop("password", ""),
        "HOST": address.pop("host", ""),
        "PORT": address.pop("port", "5432"),
        "OPTIONS": {"sslmode": "require"} | address,
    }
    if DATABASES["default"]["OPTIONS"]["sslmode"] not in {"require", "verify-ca", "verify-full"}:
        raise ImproperlyConfigured("DATABASE_URL must use sslmode=require or stricter.")

# Where copies of the database are kept: a private Cloudflare R2 bucket.
BACKUP_STORAGE = {
    "endpoint": os.environ.get("R2_ENDPOINT", ""),
    "bucket": os.environ.get("R2_BUCKET", ""),
    "key_id": os.environ.get("R2_ACCESS_KEY_ID", ""),
    "secret": os.environ.get("R2_SECRET_ACCESS_KEY", ""),
}

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": f"django.contrib.auth.password_validation.{name}"}
    for name in (
        "UserAttributeSimilarityValidator",
        "MinimumLengthValidator",
        "CommonPasswordValidator",
        "NumericPasswordValidator",
    )
]

LANGUAGE_CODE = "en"
TIME_ZONE = "Africa/Cairo"
USE_TZ = True

STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"

if not DEBUG:
    # Django only logs errors to the terminal in local development, and emails them otherwise.
    LOGGING = {
        "version": 1,
        "disable_existing_loggers": False,
        "handlers": {"console": {"class": "logging.StreamHandler"}},
        "loggers": {"django": {"handlers": ["console"], "level": "WARNING"}},
    }

# Who is told when a crawl fails.
ADMINS = [address for address in [os.environ.get("MAINTAINER_EMAIL")] if address]
SERVER_EMAIL = os.environ.get("SERVER_EMAIL", "crawler@localhost")
EMAIL_SUBJECT_PREFIX = "[Egypt PC Part Picker] "
smtp_host = os.environ.get("SMTP_HOST")
if smtp_host or not DEBUG:
    MAILERS = {
        "default": {
            "BACKEND": "django.core.mail.backends.smtp.EmailBackend",
            "OPTIONS": {
                "host": smtp_host or "localhost",
                "port": int(os.environ.get("SMTP_PORT", "587")),
                "username": os.environ.get("SMTP_USER", ""),
                "password": os.environ.get("SMTP_PASSWORD", ""),
                "use_tls": True,
                "timeout": 30,
            },
        }
    }
else:
    # Local development shows emails in the terminal instead of sending them.
    MAILERS = {"default": {"BACKEND": "django.core.mail.backends.console.EmailBackend"}}

# How many successful crawls in a row must miss a Listing before its Offer is unavailable.
MISSED_CRAWLS_BEFORE_UNAVAILABLE = int(os.environ.get("MISSED_CRAWLS_BEFORE_UNAVAILABLE", "3"))
if MISSED_CRAWLS_BEFORE_UNAVAILABLE < 1:
    raise ImproperlyConfigured("MISSED_CRAWLS_BEFORE_UNAVAILABLE must be at least 1.")

# A price last checked more than this many days ago is labelled as possibly outdated.
OLD_PRICE_DAYS = int(os.environ.get("OLD_PRICE_DAYS", "7"))
if OLD_PRICE_DAYS < 1:
    raise ImproperlyConfigured("OLD_PRICE_DAYS must be at least 1.")

# How many new Listings each crawl may open for a part number. Opening thousands in one go could
# get us blocked.
LISTINGS_OPENED_PER_CRAWL = int(os.environ.get("LISTINGS_OPENED_PER_CRAWL", "300"))
if LISTINGS_OPENED_PER_CRAWL < 0:
    raise ImproperlyConfigured("LISTINGS_OPENED_PER_CRAWL cannot be negative.")

# How long after a crawl of a Retailer started, even one that failed, the next one may start.
# Less than a day, so that a nightly crawl can start a little early.
HOURS_BETWEEN_CRAWLS = int(os.environ.get("HOURS_BETWEEN_CRAWLS", "20"))
if HOURS_BETWEEN_CRAWLS < 0:
    raise ImproperlyConfigured("HOURS_BETWEEN_CRAWLS cannot be negative.")

# Where Rules that leave it to judgement start to give a Warning.
COMPATIBILITY_LIMITS = Limits(
    tight_fit_mm=int(os.environ.get("TIGHT_FIT_MM", Limits.tight_fit_mm)),
    power_margin_percent=int(os.environ.get("POWER_MARGIN_PERCENT", Limits.power_margin_percent)),
)
if COMPATIBILITY_LIMITS.tight_fit_mm < 0 or COMPATIBILITY_LIMITS.power_margin_percent < 0:
    raise ImproperlyConfigured("TIGHT_FIT_MM and POWER_MARGIN_PERCENT cannot be negative.")
