"""Single-use account tokens (password reset / first-time setup). Only a SHA-256 hash is stored."""
import hashlib
import secrets
from datetime import timedelta

from fastapi import HTTPException, status
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.config import settings
from app.models import AccountToken, TokenPurpose, User
from app.utils.helpers import db_now


def _hash(raw: str) -> str:
    return hashlib.sha256(raw.encode()).hexdigest()


def issue(db: Session, user: User, purpose: TokenPurpose) -> str:
    """Create a token (older unused ones for this user are revoked). Caller commits."""
    now = db_now(db)
    db.execute(update(AccountToken).where(AccountToken.user_id == user.id, AccountToken.used_at.is_(None))
               .values(used_at=now))
    raw = secrets.token_urlsafe(32)
    life = timedelta(hours=settings.SETUP_TOKEN_HOURS) if purpose == TokenPurpose.SETUP \
        else timedelta(minutes=settings.RESET_TOKEN_MINUTES)
    db.add(AccountToken(user_id=user.id, token_hash=_hash(raw), purpose=purpose, expires_at=now + life))
    return raw


def link_for(raw: str, purpose: TokenPurpose) -> str:
    page = "setup-password" if purpose == TokenPurpose.SETUP else "reset-password"
    return f"{settings.FRONTEND_URL}/{page}?token={raw}"


def consume(db: Session, raw: str) -> User:
    tok = db.scalar(select(AccountToken).where(AccountToken.token_hash == _hash(raw)).with_for_update())
    if tok is None or tok.used_at is not None:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "This link is invalid or has already been used")
    now = db_now(db)
    if tok.expires_at <= now:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "This link has expired. Please request a new one")
    user = db.get(User, tok.user_id)
    if user is None or not user.is_active:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "This link is invalid or has already been used")
    tok.used_at = now
    return user
