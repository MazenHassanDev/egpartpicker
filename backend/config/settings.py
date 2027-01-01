import os
from pathlib import Path

from django.core.exceptions import ImproperlyConfigured

from compatibility import Limits

BASE_DIR = Path(__file__).resolve().parent.parent

SECRET_KEY = os.environ["DJANGO_SECRET_KEY"]
DEBUG = os.environ.get("DJANGO_DEBUG") == "1"
ALLOWED_HOSTS = os.environ.get("DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1").split(",")

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "catalog",
    "crawl",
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
