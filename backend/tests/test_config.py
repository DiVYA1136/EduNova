"""Startup configuration guards (no database needed)."""
import pytest
from pydantic import ValidationError

from app.config import Settings

PROD_DB = "postgresql://app_user:a-long-random-password@db.example.internal:5432/learntrack"
SMTP = dict(EMAIL_BACKEND="smtp", SMTP_HOST="smtp.example.com")  # production needs real email delivery


def test_production_refuses_default_or_weak_jwt_secret():
    """Review finding M4: a production deploy must not start with a forgeable default secret."""
    with pytest.raises(ValidationError):
        Settings(_env_file=None, ENVIRONMENT="production", JWT_SECRET="insecure-dev-secret", DATABASE_URL=PROD_DB)
    with pytest.raises(ValidationError):
        Settings(_env_file=None, ENVIRONMENT="production", JWT_SECRET="short-secret", DATABASE_URL=PROD_DB)
    ok = Settings(_env_file=None, ENVIRONMENT="production", JWT_SECRET="x" * 40, DATABASE_URL=PROD_DB, **SMTP)
    assert ok.ENVIRONMENT == "production"


def test_development_allows_default_secret():
    assert Settings(_env_file=None).JWT_SECRET == "insecure-dev-secret"


def test_postgres_url_normalised_for_psycopg3():
    assert Settings(_env_file=None, DATABASE_URL="postgres://u:p@h:5432/d").database_url == "postgresql+psycopg://u:p@h:5432/d"


def test_production_s3_requires_bucket_and_credentials():
    base = dict(_env_file=None, ENVIRONMENT="production", JWT_SECRET="x" * 40, STORAGE_BACKEND="s3",
                DATABASE_URL=PROD_DB)
    with pytest.raises(ValidationError):
        Settings(**base)
    ok = Settings(**base, **SMTP, S3_BUCKET="b", S3_ACCESS_KEY_ID="k", S3_SECRET_ACCESS_KEY="s")
    assert ok.STORAGE_BACKEND == "s3"


def test_default_database_is_local_learntrack(monkeypatch):
    """Local development defaults: postgres/postgres on localhost:5432, database learntrack."""
    for k in ("DATABASE_URL", "DB_HOST", "DB_PORT", "DB_NAME", "DB_USER", "DB_PASSWORD"):
        monkeypatch.delenv(k, raising=False)
    s = Settings(_env_file=None)
    assert s.database_url == "postgresql+psycopg://postgres:postgres@localhost:5432/learntrack"


def test_database_url_built_from_db_parts(monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    s = Settings(_env_file=None, DB_HOST="db.local", DB_PORT=5434, DB_NAME="lt", DB_USER="me", DB_PASSWORD="p@ss:word")
    assert s.database_url == "postgresql+psycopg://me:p%40ss%3Aword@db.local:5434/lt"


def test_explicit_database_url_wins_over_parts():
    s = Settings(_env_file=None, DATABASE_URL="postgresql://u:p@h:1/d", DB_PORT=9999)
    assert s.database_url == "postgresql+psycopg://u:p@h:1/d"


def test_non_postgres_database_is_refused():
    """There is no silent SQLite (or other) fallback: anything but PostgreSQL fails at startup."""
    with pytest.raises(ValidationError):
        Settings(_env_file=None, DATABASE_URL="sqlite:///./learntrack.db")


def test_production_requires_explicit_non_default_database(monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    base = dict(_env_file=None, ENVIRONMENT="production", JWT_SECRET="x" * 40)
    with pytest.raises(ValidationError):  # no DATABASE_URL: would silently use the dev defaults
        Settings(**base)
    with pytest.raises(ValidationError):  # the documented dev credentials
        Settings(**base, DATABASE_URL="postgresql://postgres:postgres@prod-host:5432/learntrack")
    assert Settings(**base, **SMTP, DATABASE_URL=PROD_DB).ENVIRONMENT == "production"
