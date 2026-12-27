"""Admin: assign, regenerate, list, inspect, revoke and audit permanent access codes for admin and instructor
accounts. A code changes only when an admin regenerates or revokes it."""
from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import require_admin
from app.models import AccountAccessCode, AuditLog, LoginHistory, Role, User
from app.services import access_code_service
from app.services.audit_service import audit

router = APIRouter(prefix="/api/admin", tags=["admin"])


def _account(db: Session, user_id: int) -> User:
    u = db.get(User, user_id)
    if u is None or u.role not in access_code_service.CODE_ROLES:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Admin or instructor not found")
    return u


def _status(row: AccountAccessCode | None) -> dict:
    out = {"status": access_code_service.state(row), "kind": None, "expires_at": None, "created_at": None,
           "last_used_at": None, "revoked_at": None}
    if row is not None:
        out.update(kind=row.kind, expires_at=row.expires_at, created_at=row.created_at,
                   last_used_at=row.last_used_at, revoked_at=row.revoked_at)
    return out


def issue_for(db: Session, user: User, admin: User, replace: bool = False) -> dict:
    """Assign (or, with replace, regenerate) a code and audit it. The returned dict is the only place the plain code
    appears."""
    if not user.is_active:
        raise HTTPException(status.HTTP_409_CONFLICT, "Activate the account before issuing an access code")
    row, code, replaced = access_code_service.issue(db, user, admin, replace=replace)
    audit(db, admin, "user.access_code_issue", "user", user.id, role=user.role.value, kind=row.kind,
          replaced=replaced)
    return {"code": code, **_status(row)}


@router.get("/access-codes")
def list_codes(role: Role | None = None, status_: str | None = Query(None, alias="status"),
               search: str | None = Query(None, max_length=100),
               _: User = Depends(require_admin), db: Session = Depends(get_db)) -> list[dict]:
    """Every admin and instructor with the state of their latest code (never the code or its hash)."""
    q = select(User).where(User.role.in_(access_code_service.CODE_ROLES)).order_by(User.role, User.full_name)
    if role is not None:
        q = q.where(User.role == role)
    rows = []
    for u in db.scalars(q):
        if search and search.lower() not in f"{u.full_name} {u.email}".lower():
            continue
        st = _status(access_code_service.current(db, u.id))
        if status_ and st["status"] != status_.upper():
            continue
        rows.append({"user_id": u.id, "full_name": u.full_name, "email": u.email, "role": u.role.value,
                     "is_active": u.is_active, **st})
    return rows


@router.get("/users/{user_id}/access-code")
def code_status(user_id: int, _: User = Depends(require_admin), db: Session = Depends(get_db)) -> dict:
    return _status(access_code_service.current(db, _account(db, user_id).id))


@router.post("/access-codes/assign-missing")
def assign_missing(admin: User = Depends(require_admin), db: Session = Depends(get_db)) -> list[dict]:
    """A permanent code for every active admin and instructor without an active one; existing codes are untouched.
    The returned list is the only place these codes appear."""
    has_code = select(AccountAccessCode.user_id).where(AccountAccessCode.status == "ACTIVE")
    out = []
    for u in db.scalars(select(User).where(User.role.in_(access_code_service.CODE_ROLES), User.is_active.is_(True),
                                           User.id.not_in(has_code)).order_by(User.role, User.full_name)):
        out.append({"user_id": u.id, "full_name": u.full_name, "email": u.email, "role": u.role.value,
                    **issue_for(db, u, admin)})
    db.commit()
    return out


@router.post("/users/{user_id}/access-code", status_code=status.HTTP_201_CREATED)
def issue_code(user_id: int, admin: User = Depends(require_admin), db: Session = Depends(get_db)) -> dict:
    """Assign a code to an account that has none (409 if it already has an active code)."""
    out = issue_for(db, _account(db, user_id), admin)
    db.commit()
    return out


@router.post("/users/{user_id}/access-code/regenerate", status_code=status.HTTP_201_CREATED)
def regenerate_code(user_id: int, admin: User = Depends(require_admin), db: Session = Depends(get_db)) -> dict:
    """Replace the account's active code with a new one (409 if there is none: assign instead)."""
    u = _account(db, user_id)
    if access_code_service.state(access_code_service.current(db, u.id)) != "ACTIVE":
        raise HTTPException(status.HTTP_409_CONFLICT, "This account has no active code to regenerate. Assign one.")
    out = issue_for(db, u, admin, replace=True)
    db.commit()
    return out


@router.delete("/users/{user_id}/access-code", status_code=status.HTTP_204_NO_CONTENT)
def revoke_code(user_id: int, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    u = _account(db, user_id)
    if access_code_service.revoke(db, u, admin):
        audit(db, admin, "user.access_code_revoke", "user", u.id, role=u.role.value)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


_EVENTS = {"user.access_code_issue": "issued", "instructor.access_code_issue": "issued",
           "user.access_code_revoke": "revoked", "instructor.access_code_revoke": "revoked",
           "user.access_code_verified": "verified"}


@router.get("/users/{user_id}/access-code/history")
def code_history(user_id: int, _: User = Depends(require_admin), db: Session = Depends(get_db)) -> list[dict]:
    """Issued / regenerated / revoked / verified (audit log) plus refused attempts tied to this account."""
    u = _account(db, user_id)
    out = []
    for a in db.scalars(select(AuditLog).where(AuditLog.entity_type == "user", AuditLog.entity_id == u.id,
                                               AuditLog.action.in_(_EVENTS)).order_by(AuditLog.id.desc()).limit(200)):
        event = _EVENTS[a.action]
        if event == "issued" and (a.details or {}).get("replaced"):
            event = "regenerated"
        actor = db.get(User, a.actor_id) if a.actor_id else None
        out.append({"at": a.created_at, "event": event, "by": actor.full_name if actor else None,
                    "detail": (a.details or {}).get("kind")})
    for h in db.scalars(select(LoginHistory).where(LoginHistory.user_id == u.id,
                                                   LoginHistory.failure_reason.like("access_code%")
                                                   | (LoginHistory.failure_reason == "inactive"))
                        .order_by(LoginHistory.login_id.desc()).limit(200)):
        out.append({"at": h.login_time, "event": "refused", "by": None, "detail": h.failure_reason,
                    "ip": str(h.ip_address) if h.ip_address else None})
    out.sort(key=lambda e: e["at"], reverse=True)
    return out[:200]
