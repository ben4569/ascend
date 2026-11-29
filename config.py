import os
from datetime import timedelta
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")


def env_bool(name, default=False):
    value = os.getenv(name)
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


class Config:
    ENV = os.getenv("FLASK_ENV", "development").lower()
    IS_PRODUCTION = ENV == "production"

    DEBUG = env_bool("DEBUG", False)

    if IS_PRODUCTION and DEBUG:
        raise RuntimeError("DEBUG must be disabled in production.")

    SECRET_KEY = os.getenv("SECRET_KEY") or os.getenv("SESSION_SECRET")
    if not SECRET_KEY or len(SECRET_KEY) < 32:
        raise RuntimeError("A strong SECRET_KEY is required.")

    DATABASE_URL = os.getenv("DATABASE_URL")
    if not DATABASE_URL:
        raise RuntimeError("DATABASE_URL is required.")

    GOOGLE_CLIENT_ID = os.getenv("GOOGLE_CLIENT_ID")
    GOOGLE_CLIENT_SECRET = os.getenv("GOOGLE_CLIENT_SECRET")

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

    HOST = os.getenv("HOST", "127.0.0.1")
    PORT = int(os.getenv("PORT", "5000"))


    WTF_CSRF_ENABLED = True
    WTF_CSRF_CHECK_DEFAULT = True
    WTF_CSRF_METHODS = {"POST", "PUT", "PATCH", "DELETE"}
    WTF_CSRF_HEADERS = ["X-CSRFToken", "X-CSRF-Token"]
    WTF_CSRF_TIME_LIMIT = 3600

    RATELIMIT_ENABLED = True
    RATELIMIT_STORAGE_URI = os.getenv(
        "RATELIMIT_STORAGE_URI", "memory://"
    )
    RATELIMIT_STRATEGY = "sliding-window-counter"
    RATELIMIT_HEADERS_ENABLED = True

    if IS_PRODUCTION and RATELIMIT_STORAGE_URI == "memory://":
        raise RuntimeError(
            "Production requires shared rate-limit storage. "
            "Configure RATELIMIT_STORAGE_URI."
        )


    AUTO_INIT_DB = env_bool("AUTO_INIT_DB", False)
