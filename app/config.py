import os
from datetime import timedelta


class Config:
    SECRET_KEY = os.environ.get("FLASK_SECRET_KEY", "dev-secret-key-change-in-production")

    # Database configuration: use PostgreSQL from DATABASE_URL, fallback to SQLite for local dev
    _db_url = os.environ.get("DATABASE_URL", "")
    if _db_url.startswith("postgres://"):
        _db_url = _db_url.replace("postgres://", "postgresql://", 1)
    SQLALCHEMY_DATABASE_URI = _db_url or "sqlite:///codebase_tour_guide.db"
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    SQLALCHEMY_ENGINE_OPTIONS = {
        "pool_pre_ping": True,
        "pool_recycle": 280,
    }

    # Session security
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    SESSION_COOKIE_SECURE = os.environ.get("FLASK_ENV") == "production"
    PERMANENT_SESSION_LIFETIME = timedelta(days=7)

    # External APIs
    GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY", "")
    GEMINI_MODEL = os.environ.get("GEMINI_MODEL", "gemini-3.8-flash")
    GITHUB_TOKEN = os.environ.get("GITHUB_TOKEN", "")

    # Celery / Redis
    CELERY_ENABLED = os.environ.get("CELERY_ENABLED", "false").lower() in ("true", "1", "yes")
    REDIS_URL = os.environ.get("REDIS_URL", "redis://localhost:6379/0")
    CELERY_BROKER_URL = REDIS_URL
    CELERY_RESULT_BACKEND = REDIS_URL

    # Analysis limits
    MAX_REPO_SIZE_MB = int(os.environ.get("MAX_REPO_SIZE_MB", "100"))
    MAX_FILE_COUNT = int(os.environ.get("MAX_FILE_COUNT", "500"))
    MAX_FILE_SIZE_KB = int(os.environ.get("MAX_FILE_SIZE_KB", "500"))
    MAX_AI_FILES = int(os.environ.get("MAX_AI_FILES", "20"))
    CLONE_TIMEOUT_SECONDS = int(os.environ.get("CLONE_TIMEOUT_SECONDS", "120"))


class TestConfig(Config):
    TESTING = True
    SQLALCHEMY_DATABASE_URI = "sqlite:///:memory:"
    SECRET_KEY = "test-secret-key"
    CELERY_ENABLED = False
    SESSION_COOKIE_SECURE = False
    GEMINI_API_KEY = ""
