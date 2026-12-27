"""Password hashing (bcrypt) and JWT helpers."""
from datetime import datetime, timedelta, timezone

from jose import JWTError, jwt
from passlib.context import CryptContext

from app.config import settings

_pwd = CryptContext(schemes=["bcrypt"], deprecated="auto")


def hash_password(password: str) -> str:
    return _pwd.hash(password)


def verify_password(password: str, hashed: str) -> bool:
    try:
        return _pwd.verify(password, hashed)
    except ValueError:
        return False


def password_version(changed_at: datetime | None) -> int:
    """Millisecond stamp of the last password change (0 = never), carried in access tokens as "pwv"."""
    return int(changed_at.timestamp() * 1000) if changed_at is not None else 0


def create_access_token(sub: int, role: str, expires_delta: timedelta | None = None, sid: int | None = None,
                        pwv: int | None = None) -> str:
    now = datetime.now(timezone.utc)
    exp = now + (expires_delta if expires_delta is not None else timedelta(minutes=settings.JWT_EXPIRE_MINUTES))
    payload = {"sub": str(sub), "role": role, "iat": int(now.timestamp()), "exp": int(exp.timestamp())}
    if sid is not None:
        payload["sid"] = int(sid)  # login_history.login_id of this session (lets sign-out end it)
    if pwv is not None:
        payload["pwv"] = int(pwv)  # password version: a later password change ends this token, even within a second
    return jwt.encode(payload, settings.JWT_SECRET, algorithm=settings.JWT_ALGORITHM)


def decode_access_token(token: str) -> dict | None:
    """Return the payload, or None when the token is invalid or expired (or is not an access token)."""
    try:
        payload = jwt.decode(token, settings.JWT_SECRET, algorithms=[settings.JWT_ALGORITHM])
    except JWTError:
        return None
    return None if payload.get("purpose") else payload


GATE_MINUTES = 10


def create_gate_token(user_id: int, role: str, code_id: int, nonce: str) -> str:
    """Proof that this account's access code was just verified. It only lets the password step of the same account
    proceed, for GATE_MINUTES, once (the nonce must still match the code row)."""
    now = datetime.now(timezone.utc)
    payload = {"purpose": "access_gate", "uid": int(user_id), "role": role, "cid": int(code_id), "nonce": nonce,
               "iat": int(now.timestamp()), "exp": int((now + timedelta(minutes=GATE_MINUTES)).timestamp())}
    return jwt.encode(payload, settings.JWT_SECRET, algorithm=settings.JWT_ALGORITHM)


def read_gate_token(token: str | None) -> dict | None:
    if not token:
        return None
    try:
        payload = jwt.decode(token, settings.JWT_SECRET, algorithms=[settings.JWT_ALGORITHM])
    except JWTError:
        return None
    if payload.get("purpose") != "access_gate":
        return None
    if not all(isinstance(payload.get(k), t) for k, t in (("uid", int), ("cid", int), ("role", str), ("nonce", str))):
        return None
    return payload
