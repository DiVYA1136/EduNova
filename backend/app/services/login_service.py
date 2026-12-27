"""Login history: one row per sign-in attempt. Never stores the typed email or password."""
from fastapi import Request
from sqlalchemy.orm import Session

from app.models import LoginHistory
from app.utils.helpers import utcnow


def record(db: Session, request: Request, *, user_id: int | None, status: str, reason: str | None = None,
           portal: str | None = None) -> LoginHistory:
    row = LoginHistory(user_id=user_id, login_status=status, failure_reason=reason,
                       portal=(portal or None) and portal.lower(),
                       ip_address=request.client.host if request.client and _is_ip(request.client.host) else None,
                       user_agent=(request.headers.get("user-agent") or "")[:300] or None)
    db.add(row)
    db.flush()
    return row


def end_session(db: Session, login_id: int, user_id: int) -> None:
    row = db.get(LoginHistory, login_id)
    if row is not None and row.user_id == user_id and row.logout_time is None:
        row.logout_time = utcnow()


def is_ended(db: Session, login_id: int) -> bool:
    row = db.get(LoginHistory, login_id)
    return row is None or row.logout_time is not None


def _is_ip(host: str) -> bool:
    import ipaddress
    try:
        ipaddress.ip_address(host)
        return True
    except ValueError:
        return False
