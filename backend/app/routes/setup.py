"""One-time first-admin setup for a new deployment (no admin account yet).

Admin accounts are created only by other admins, so on an empty database nobody could ever sign in. This route
creates the first admin once: it needs the server's BOOTSTRAP_TOKEN (environment only, compared here), works only
while no admin account exists and no setup has completed, is rate limited, and never signs anyone in. The new admin
then signs in like every other admin with email and password. If admin access codes are switched on
(ADMIN_CODE_REQUIRED), it also receives a permanent code, shown once, to enter first."""
import hmac

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.config import settings
from app.database import get_db
from app.models import AuditLog, Role, User
from app.routes.access_codes import _status as code_status
from app.schemas.auth import FirstAdminSetup
from app.schemas.user import UserOut
from app.services import access_code_service, auth_service
from app.services.audit_service import audit
from app.utils.rate_limit import limiter

router = APIRouter(prefix="/api/setup", tags=["setup"])
NOT_AVAILABLE = "First-admin setup is not available. An administrator account already exists or setup is switched off."


def _available(db: Session) -> bool:
    if not settings.BOOTSTRAP_TOKEN:
        return False
    if db.scalar(select(User.id).where(User.role == Role.ADMIN).limit(1)):  # any admin, active or not
        return False
    return not db.scalar(select(AuditLog.id).where(AuditLog.action == "setup.first_admin").limit(1))


@router.get("/status")
def setup_status(db: Session = Depends(get_db)) -> dict:
    return {"available": _available(db)}


@router.post("/first-admin", status_code=status.HTTP_201_CREATED)
def first_admin(data: FirstAdminSetup, request: Request, db: Session = Depends(get_db)) -> dict:
    ip = request.client.host if request.client else "?"
    key = f"setup:{ip}"
    limiter.check(key, settings.BOOTSTRAP_MAX_ATTEMPTS, settings.BOOTSTRAP_WINDOW_SECONDS,
                  "Too many setup attempts. Please wait 15 minutes and try again.")
    if not _available(db):
        raise HTTPException(status.HTTP_404_NOT_FOUND, NOT_AVAILABLE)
    if not hmac.compare_digest(data.token.encode(), settings.BOOTSTRAP_TOKEN.encode()):
        limiter.hit(key)
        audit(db, None, "setup.first_admin_refused", "setup", None, ip=ip)
        db.commit()
        raise HTTPException(status.HTTP_403_FORBIDDEN, "The setup token is not valid.")
    # Serialise concurrent attempts, then check again inside the lock: only one first admin can ever be created.
    db.execute(text("SELECT pg_advisory_xact_lock(hashtext('learning-portal-first-admin'))"))
    if not _available(db):
        raise HTTPException(status.HTTP_404_NOT_FOUND, NOT_AVAILABLE)
    user = auth_service.create_user(db, data, Role.ADMIN, bootstrap=True)
    audit(db, None, "setup.first_admin", "user", user.id, email=user.email, ip=ip)
    # A code only when admins need one to sign in (ADMIN_CODE_REQUIRED; off by default).
    access_code = None
    if access_code_service.needs_code(Role.ADMIN):
        row, code, _ = access_code_service.issue(db, user, None)
        audit(db, None, "user.access_code_issue", "user", user.id, role=user.role.value, kind=row.kind, replaced=False,
              source="first_admin_setup")
        access_code = {"code": code, **code_status(row)}
    db.commit()
    db.refresh(user)
    limiter.reset(key)
    # The admin sign-in page sends the admin to the code step first when one is needed.
    return {"user": UserOut.model_validate(user).model_dump(mode="json"), "access_code": access_code,
            "next": access_code_service.NEXT_PAGE[Role.ADMIN]}
