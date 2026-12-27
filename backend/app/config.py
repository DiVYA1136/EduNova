
"""Application settings loaded from environment variables (.env in development)."""
from functools import lru_cache
from urllib.parse import quote

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

DEV_JWT_SECRET = "insecure-dev-secret"
DEV_DB_CREDENTIALS = "postgres:postgres@"  # local-development defaults; refused in production


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    # "production" turns on startup guards (see _production_guards).
    ENVIRONMENT: str = "development"

    # PostgreSQL is the only supported database.
    # DATABASE_URL wins when set; otherwise the URL is built from the DB_* parts.
    # The defaults are for LOCAL DEVELOPMENT ONLY (see docker-compose.yml).
    DATABASE_URL: str = ""
    DB_HOST: str = "localhost"
    DB_PORT: int = 5432
    DB_NAME: str = "learntrack"
    DB_USER: str = "postgres"
    DB_PASSWORD: str = "postgres"
    TEST_DATABASE_URL: str = "postgresql+psycopg://postgres:postgres@localhost:5432/learntrack_test"

    JWT_SECRET: str = DEV_JWT_SECRET
    JWT_ALGORITHM: str = "HS256"
    JWT_EXPIRE_MINUTES: int = 60
    CORS_ORIGINS: str = "http://localhost:5173"

    # OpenAI / OpenRouter configuration
    OPENAI_API_KEY: str = ""
    OPENAI_MODEL: str = "gpt-4.1-mini"
    OPENAI_BASE_URL: str = "https://api.openai.com/v1"
    AI_TIMEOUT_SECONDS: float = 90.0

    # Email: "console" writes .eml files to EMAIL_OUTBOX_DIR (development); "smtp" sends for real.
    EMAIL_BACKEND: str = "console"
    EMAIL_FROM: str = "EduNova <no-reply@learntrack.local>"
    EMAIL_OUTBOX_DIR: str = "dev_outbox"
    SMTP_HOST: str = ""
    SMTP_PORT: int = 587
    SMTP_USERNAME: str = ""
    SMTP_PASSWORD: str = ""
    SMTP_STARTTLS: bool = True
    SMTP_SSL: bool = False

    FRONTEND_URL: str = "http://localhost:5173"
    APP_NAME: str = "EduNova"

    # Public student sign-up. Off: administrators create every student and instructor account.
    ALLOW_STUDENT_REGISTRATION: bool = False
    RESET_TOKEN_MINUTES: int = 60
    SETUP_TOKEN_HOURS: int = 72
    FORGOT_MAX_PER_HOUR: int = 5
    MESSAGES_PER_MINUTE: int = 30
    FULLSCREEN_MAX_WARNINGS: int = 2

    STORAGE_BACKEND: str = "local"
    UPLOAD_DIR: str = "uploads"
    MAX_UPLOAD_MB: int = 20
    MAX_VIDEO_MB: int = 200
    MAX_ASSIGNMENT_FILES: int = 10

    S3_BUCKET: str = ""
    S3_ENDPOINT_URL: str = ""
    S3_ACCESS_KEY_ID: str = ""
    S3_SECRET_ACCESS_KEY: str = ""
    S3_REGION: str = "auto"

    LOG_LEVEL: str = "INFO"

    # Rate limits (in-process; see app/utils/rate_limit.py)
    LOGIN_MAX_FAILURES: int = 10
    LOGIN_WINDOW_SECONDS: int = 300
    GENERATE_MAX_PER_HOUR: int = 30

    # Instructor access codes
    INSTRUCTOR_CODE_REQUIRED: bool = True

    # Admins sign in with email and password only (off).
    ADMIN_CODE_REQUIRED: bool = False
    ACCESS_CODE_MAX_FAILURES_PER_IP: int = 5
    ACCESS_CODE_MAX_FAILURES_TOTAL: int = 50
    ACCESS_CODE_WINDOW_SECONDS: int = 900

    # One-time first-admin setup (/setup).
    BOOTSTRAP_TOKEN: str = ""
    BOOTSTRAP_MAX_ATTEMPTS: int = 5
    BOOTSTRAP_WINDOW_SECONDS: int = 900

    # Seconds of network grace accepted on submit payloads after expires_at.
    SUBMIT_GRACE_SECONDS: int = 5

    @model_validator(mode="after")
    def _database_guards(self):
        if not self.database_url.startswith("postgresql+psycopg://"):
            raise ValueError(
                "DATABASE_URL must be a PostgreSQL URL "
                "(postgresql://...); no other database is supported"
            )

        if self.ENVIRONMENT.lower() == "production":
            if not self.DATABASE_URL:
                raise ValueError("DATABASE_URL must be set explicitly in production")

            if DEV_DB_CREDENTIALS in self.DATABASE_URL:
                raise ValueError(
                    "DATABASE_URL uses the local-development credentials; "
                    "set real ones in production"
                )

        return self

    @model_validator(mode="after")
    def _production_guards(self):
        if self.ENVIRONMENT.lower() == "production":
            if self.JWT_SECRET == DEV_JWT_SECRET or len(self.JWT_SECRET) < 32:
                raise ValueError(
                    "JWT_SECRET must be set to a random value of at least 32 characters in production"
                )

            if self.STORAGE_BACKEND == "s3" and not (
                self.S3_BUCKET and self.S3_ACCESS_KEY_ID and self.S3_SECRET_ACCESS_KEY
            ):
                raise ValueError(
                    "STORAGE_BACKEND=s3 needs S3_BUCKET, S3_ACCESS_KEY_ID and S3_SECRET_ACCESS_KEY"
                )

            if self.EMAIL_BACKEND != "smtp" or not self.SMTP_HOST:
                raise ValueError(
                    "Production needs EMAIL_BACKEND=smtp and SMTP_HOST "
                    "(password reset and setup links)"
                )

        return self

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.CORS_ORIGINS.split(",") if o.strip()]

    @property
    def database_url(self) -> str:
        # Render/Heroku style URLs start with postgres://.
        # Normalise for SQLAlchemy + psycopg3.
        url = self.DATABASE_URL or (
            f"postgresql://{quote(self.DB_USER, safe='')}:"
            f"{quote(self.DB_PASSWORD, safe='')}"
            f"@{self.DB_HOST}:{self.DB_PORT}/{self.DB_NAME}"
        )

        if url.startswith("postgres://"):
            url = "postgresql+psycopg://" + url[len("postgres://"):]
        elif url.startswith("postgresql://"):
            url = "postgresql+psycopg://" + url[len("postgresql://"):]

        return url


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
