from datetime import timedelta
from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    ENVIRONMENT: str = "local"
    DJANGO_SECRET_KEY: str = "insecure-dev-key"
    DJANGO_DEBUG: bool = True
    DJANGO_ALLOWED_HOSTS: str = "localhost,127.0.0.1,core-api"
    DJANGO_TIME_ZONE: str = "Asia/Kolkata"

    POSTGRES_DB: str = "medcore"
    POSTGRES_USER: str = "medcore_app"
    POSTGRES_PASSWORD: str = "medcore_local_secret"
    POSTGRES_HOST: str = "postgres"
    POSTGRES_PORT: int = 5432

    REDIS_CELERY_URL: str = "redis://redis:6379/0"
    REDIS_LOCK_URL: str = "redis://redis:6379/1"
    REDIS_CACHE_URL: str = "redis://redis:6379/2"

    JWT_PRIVATE_KEY_PATH: str = "/run/secrets/jwt_private.pem"
    JWT_PUBLIC_KEY_PATH: str = "/run/secrets/jwt_public.pem"

    # Phase 3 Billing & S3 Storage
    PAYMENT_WEBHOOK_SECRET: str = "whsec_local_dev_hmac_secret_2026"
    AWS_REGION: str = "ap-south-1"
    AWS_S3_BUCKET_NAME: str = ""


env = Settings()

BASE_DIR = Path(__file__).resolve().parent.parent
SECRET_KEY = env.DJANGO_SECRET_KEY
DEBUG = env.DJANGO_DEBUG
ALLOWED_HOSTS = [h.strip() for h in env.DJANGO_ALLOWED_HOSTS.split(",") if h.strip()]

PAYMENT_WEBHOOK_SECRET = env.PAYMENT_WEBHOOK_SECRET
AWS_REGION = "ap-south-1"
AWS_S3_BUCKET_NAME = ""

TIME_ZONE = env.DJANGO_TIME_ZONE
USE_TZ = True

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    # Third-party
    "rest_framework",
    "rest_framework_simplejwt.token_blacklist",
    "corsheaders",
    # Domain apps
    "apps.common",
    "apps.tenancy",
    "apps.iam",
    "apps.clinical",
    "apps.billing",
]

AUTH_USER_MODEL = "iam.User"

MIDDLEWARE = [
    "config.middleware.KubernetesHealthCheckMiddleware",
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "corsheaders.middleware.CorsMiddleware",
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
        "DIRS": [],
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
        "NAME": env.POSTGRES_DB,
        "USER": env.POSTGRES_USER,
        "PASSWORD": env.POSTGRES_PASSWORD,
        "HOST": env.POSTGRES_HOST,
        "PORT": env.POSTGRES_PORT,
        "CONN_MAX_AGE": 60,
        "CONN_HEALTH_CHECKS": True,
    }
}

CACHES = {
    "default": {
        "BACKEND": "django.core.cache.backends.redis.RedisCache",
        "LOCATION": env.REDIS_CACHE_URL,
    }
}

REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": (
        "rest_framework_simplejwt.authentication.JWTAuthentication",
    ),
    "DEFAULT_PERMISSION_CLASSES": (
        "rest_framework.permissions.IsAuthenticated",
    ),
}

_private_key_file = Path(env.JWT_PRIVATE_KEY_PATH)
_public_key_file = Path(env.JWT_PUBLIC_KEY_PATH)

SIMPLE_JWT = {
    "ALGORITHM": "RS256",
    "SIGNING_KEY": _private_key_file.read_text() if _private_key_file.exists() else "",
    "VERIFYING_KEY": _public_key_file.read_text() if _public_key_file.exists() else "",
    "ACCESS_TOKEN_LIFETIME": timedelta(minutes=15),
    "REFRESH_TOKEN_LIFETIME": timedelta(days=7),
    "ROTATE_REFRESH_TOKENS": True,
    "BLACKLIST_AFTER_ROTATION": True,
    "UPDATE_LAST_LOGIN": True,
    "USER_ID_FIELD": "id",
    "USER_ID_CLAIM": "sub",
}

CELERY_BROKER_URL = env.REDIS_CELERY_URL
CELERY_RESULT_BACKEND = env.REDIS_CELERY_URL
CELERY_TASK_SERIALIZER = "json"
CELERY_ACCEPT_CONTENT = ["json"]
CELERY_TIMEZONE = "UTC"

STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"

STORAGES = {
    "default": {
        "BACKEND": "django.core.files.storage.FileSystemStorage",
    },
    "staticfiles": {
        "BACKEND": "whitenoise.storage.CompressedStaticFilesStorage",
    },
}
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
