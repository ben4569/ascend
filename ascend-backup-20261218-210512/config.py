import os
from datetime import timedelta
from pathlib import Path
from urllib.parse import urlparse

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")


def env_bool(name, default=False):
    value = os.getenv(name)
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def env_int(name, default):
    value = os.getenv(name)
    try:
        result = int(value) if value is not None else default
    except ValueError as exc:
        raise RuntimeError(f"{name} must be an integer.") from exc

    if result < 0:
        raise RuntimeError(f"{name} cannot be negative.")

    return result


class Config:
    ENV = os.getenv(
        "APP_ENV",
        os.getenv("FLASK_ENV", "development")
    ).strip().lower()

    if ENV not in {"development", "testing", "production"}:
        raise RuntimeError("APP_ENV must be development, testing or production.")

    IS_PRODUCTION = ENV == "production"
    TESTING = ENV == "testing"

    DEBUG = env_bool("DEBUG", False)

    if IS_PRODUCTION and DEBUG:
        raise RuntimeError("DEBUG must be disabled in production.")

    SECRET_KEY = os.getenv("SECRET_KEY") or os.getenv("SESSION_SECRET")

    if not SECRET_KEY or len(SECRET_KEY) < 32:
        raise RuntimeError("A strong SECRET_KEY of at least 32 characters is required.")

    DATABASE_URL = os.getenv("DATABASE_URL")

    if not DATABASE_URL:
        raise RuntimeError("DATABASE_URL is required.")

    GOOGLE_CLIENT_ID = os.getenv("GOOGLE_CLIENT_ID")
    GOOGLE_CLIENT_SECRET = os.getenv("GOOGLE_CLIENT_SECRET")

    APPLE_CLIENT_ID = os.getenv("APPLE_CLIENT_ID")
    APPLE_CLIENT_SECRET = os.getenv("APPLE_CLIENT_SECRET")

    FACEBOOK_CLIENT_ID = os.getenv("FACEBOOK_CLIENT_ID")
    FACEBOOK_CLIENT_SECRET = os.getenv("FACEBOOK_CLIENT_SECRET")

    APP_BASE_URL = os.getenv(
        "APP_BASE_URL",
        "http://localhost:5173"
    ).rstrip("/")

    AUTH_BASE_URL = os.getenv(
        "AUTH_BASE_URL",
        "http://localhost:5000"
    ).rstrip("/")

    parsed_auth_url = urlparse(AUTH_BASE_URL)

    if not parsed_auth_url.scheme or not parsed_auth_url.hostname:
        raise RuntimeError("AUTH_BASE_URL must be a valid absolute URL.")

    if parsed_auth_url.username or parsed_auth_url.password:
        raise RuntimeError("AUTH_BASE_URL cannot contain credentials.")

    if parsed_auth_url.query or parsed_auth_url.fragment:
        raise RuntimeError("AUTH_BASE_URL cannot contain a query or fragment.")

    if IS_PRODUCTION and parsed_auth_url.scheme != "https":
        raise RuntimeError("AUTH_BASE_URL must use HTTPS in production.")

    parsed_app_url = urlparse(APP_BASE_URL)

    if not parsed_app_url.scheme or not parsed_app_url.hostname:
        raise RuntimeError("APP_BASE_URL must be a valid absolute URL.")

    if parsed_app_url.username or parsed_app_url.password:
        raise RuntimeError("APP_BASE_URL cannot contain credentials.")

    if parsed_app_url.query or parsed_app_url.fragment:
        raise RuntimeError("APP_BASE_URL cannot contain a query or fragment.")

    if IS_PRODUCTION and parsed_app_url.scheme != "https":
        raise RuntimeError("APP_BASE_URL must use HTTPS in production.")

    ALLOWED_HOSTS = [
        host.strip().lower().rstrip(".")
        for host in os.getenv(
            "ALLOWED_HOSTS",
            "localhost,127.0.0.1"
        ).split(",")
        if host.strip()
    ]

    if IS_PRODUCTION:
        if not ALLOWED_HOSTS:
            raise RuntimeError("ALLOWED_HOSTS must be configured in production.")

        if "*" in ALLOWED_HOSTS:
            raise RuntimeError("Wildcard hosts are not allowed in production.")

        required_hosts = {
            parsed_app_url.hostname.lower().rstrip("."),
            parsed_auth_url.hostname.lower().rstrip("."),
        }

        missing_hosts = required_hosts.difference(ALLOWED_HOSTS)

        if missing_hosts:
            raise RuntimeError(
                "APP_BASE_URL and AUTH_BASE_URL hostnames must be included "
                "in ALLOWED_HOSTS."
            )

    TRUSTED_HOSTS = ALLOWED_HOSTS

    TRUSTED_PROXY_HOPS = env_int("TRUSTED_PROXY_HOPS", 0)

    SESSION_COOKIE_NAME = (
        "__Host-ascend_session" if IS_PRODUCTION else "ascend_session"
    )
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SECURE = IS_PRODUCTION
    SESSION_COOKIE_SAMESITE = "Lax"
    SESSION_COOKIE_PATH = "/"
    SESSION_COOKIE_DOMAIN = None

    PERMANENT_SESSION_LIFETIME = timedelta(hours=8)
    SESSION_REFRESH_EACH_REQUEST = False

    MAX_CONTENT_LENGTH = 2 * 1024 * 1024

    HOST = os.getenv(
        "HOST",
        "0.0.0.0" if IS_PRODUCTION else "127.0.0.1"
    )
    PORT = env_int("PORT", 5000)

    PREFERRED_URL_SCHEME = "https" if IS_PRODUCTION else "http"

    WTF_CSRF_ENABLED = True
    WTF_CSRF_CHECK_DEFAULT = True
    WTF_CSRF_METHODS = {"POST", "PUT", "PATCH", "DELETE"}
    WTF_CSRF_HEADERS = ["X-CSRFToken", "X-CSRF-Token"]
    WTF_CSRF_TIME_LIMIT = 3600
    WTF_CSRF_SSL_STRICT = IS_PRODUCTION

    REDIS_URL = os.getenv("REDIS_URL")

    RATELIMIT_STORAGE_URI = os.getenv(
        "RATELIMIT_STORAGE_URI",
        REDIS_URL or "memory://"
    )
    RATELIMIT_STRATEGY = "sliding-window-counter"
    RATELIMIT_HEADERS_ENABLED = True

    if IS_PRODUCTION and not RATELIMIT_STORAGE_URI.startswith(
        ("redis://", "rediss://")
    ):
        raise RuntimeError(
            "Production requires shared Redis storage. "
            "Configure REDIS_URL or RATELIMIT_STORAGE_URI."
        )

    AUTO_INIT_DB = env_bool("AUTO_INIT_DB", False)

    if IS_PRODUCTION and AUTO_INIT_DB:
        raise RuntimeError(
            "AUTO_INIT_DB must be disabled in production. "
            "Use controlled database migrations."
        )
