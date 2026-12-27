"""Six-digit access codes for admin and instructor accounts.

The plain code exists only in the admin's response at issue time (or the setup command's output). Verifying a code
never signs anyone in: it returns a short-lived, single-use pass for the password step of that one account."""
import hashlib
import hmac
import secrets
from fastapi import HTTPException, status
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.config import settings
from app.models import AccountAccessCode, Role, User
from app.utils.helpers import utcnow

CODE_ROLES = (Role.ADMIN, Role.INSTRUCTOR)
NEXT_PAGE = {Role.ADMIN: "/admin/login", Role.INSTRUCTOR: "/instructor/login"}
# One message for every refusal, so the screen never tells whether a code exists, expired or belongs to someone.
REFUSED = "That code is invalid or expired. Check the six digits from your administrator, or ask for a new code."


def code_hash(code: str) -> str:
    # Keyed with the server secret (the prefix is kept from the instructor-only version so old codes still match).
    key = ("instructor-access-code:" + settings.JWT_SECRET).encode()
    return hmac.new(key, code.encode(), hashlib.sha256).hexdigest()


def needs_code(role: Role) -> bool:
    if role == Role.INSTRUCTOR:
        return settings.INSTRUCTOR_CODE_REQUIRED
    if role == Role.ADMIN:
        return settings.ADMIN_CODE_REQUIRED
    return False


def _revoke_active(db: Session, user_id: int, admin_id: int | None) -> int:
    return db.execute(update(AccountAccessCode)
                      .where(AccountAccessCode.user_id == user_id, AccountAccessCode.status == "ACTIVE")
                      .values(status="REVOKED", revoked_at=utcnow(), revoked_by=admin_id, gate_nonce=None)).rowcount


class CodeExists(HTTPException):
    def __init__(self):
        super().__init__(status.HTTP_409_CONFLICT, "This account already has an active access code. Use Regenerate "
                                                   "to replace it, or Revoke to end it.")


def issue(db: Session, user: User, admin: User | None, replace: bool = False,
          kind: str = "STANDARD") -> tuple[AccountAccessCode, str, bool]:
    """Permanent code for the account (valid until revoked or regenerated). Without replace an account that already
    has an active code is refused (CodeExists), so a code never changes by accident. Returns the row, the plain code
    and whether an earlier active code was replaced. admin=None means the server-side setup command."""
    if user.role not in CODE_ROLES:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Admin or instructor not found")
    if not replace and state(current(db, user.id)) == "ACTIVE":  # an older code that already expired doesn't count
        raise CodeExists()
    replaced = _revoke_active(db, user.id, admin.id if admin else None) > 0
    db.flush()
    for _ in range(50):
        code = f"{secrets.randbelow(1_000_000):06d}"
        h = code_hash(code)
        # Never hand out digits any account has had before, active or revoked.
        if not db.scalar(select(AccountAccessCode.id).where(AccountAccessCode.code_hash == h).limit(1)):
            break
    else:  # practically unreachable unless tens of thousands of codes exist
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "Could not generate a unique code; try again")
    row = AccountAccessCode(user_id=user.id, role=user.role.value, kind=kind, code_hash=h,
                            created_by=admin.id if admin else None, expires_at=None)
    db.add(row)
    db.flush()
    return row, code, replaced


def revoke(db: Session, user: User, admin: User) -> bool:
    return _revoke_active(db, user.id, admin.id) > 0


def current(db: Session, user_id: int) -> AccountAccessCode | None:
    return db.scalar(select(AccountAccessCode).where(AccountAccessCode.user_id == user_id)
                     .order_by(AccountAccessCode.status.asc(), AccountAccessCode.created_at.desc()).limit(1))


def state(row: AccountAccessCode | None) -> str:
    if row is None:
        return "NONE"
    if row.status == "ACTIVE" and row.expires_at is not None and row.expires_at <= utcnow():
        return "EXPIRED"
    return row.status


class CodeRejected(HTTPException):
    """Always shown as REFUSED; the precise reason goes to login history only."""

    def __init__(self, reason: str, user_id: int | None):
        super().__init__(status.HTTP_400_BAD_REQUEST, REFUSED)
        self.reason, self.user_id = reason, user_id


def verify(db: Session, code: str, role: Role) -> tuple[User, AccountAccessCode, str]:
    """The account owning this active (and, for older rows, unexpired) code for this role, its row and a fresh pass nonce."""
    rows = db.scalars(select(AccountAccessCode).where(AccountAccessCode.code_hash == code_hash(code))
                      .order_by(AccountAccessCode.created_at.desc())).all()
    row = next((r for r in rows if r.status == "ACTIVE"), rows[0] if rows else None)
    if row is None or row.role != role.value:
        raise CodeRejected("access_code_invalid" if row is None else "access_code_wrong_role", None)
    if row.status == "REVOKED":
        raise CodeRejected("access_code_revoked", row.user_id)
    if row.expires_at is not None and row.expires_at <= utcnow():
        raise CodeRejected("access_code_expired", row.user_id)
    user = db.get(User, row.user_id)
    if user is None or user.role != role or not user.is_active:
        raise CodeRejected("inactive", row.user_id)
    row.last_used_at = utcnow()
    row.gate_nonce = secrets.token_hex(16)  # a newer verification replaces any earlier pass
    return user, row, row.gate_nonce


def pass_holder(db: Session, gate: dict | None, user_id: int | None, role: Role | None) -> AccountAccessCode | None:
    """The code row behind a valid pass for exactly this account and role, else None."""
    if gate is None or user_id is None or gate["uid"] != user_id or (role is not None and gate["role"] != role.value):
        return None
    row = db.get(AccountAccessCode, gate["cid"])
    if (row is None or row.user_id != user_id or row.status != "ACTIVE" or row.gate_nonce is None
            or not hmac.compare_digest(row.gate_nonce, gate["nonce"])
            or (row.expires_at is not None and row.expires_at <= utcnow())):
        return None
    return row
