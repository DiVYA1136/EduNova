from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy import exists, func, select
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import require_admin
from app.models import AssessmentAttempt, Course, Enrollment, Role, User
from app.schemas.user import AdminUserCreate, UserCreatedOut, UserOut, UserUpdate, UserWithStats
from app.routes import access_codes
from app.services import access_code_service
from app.models import TokenPurpose
from app.services import user_service
from app.services import email_service, token_service
from app.services import analytics_service, auth_service
from app.services.audit_service import audit
from app.models import AuditLog
from app.schemas.audit import AuditLogOut
from app.utils.pagination import Page, page_params, paginate
from datetime import date, timedelta
from app.utils.helpers import utcnow
from app.utils.security import hash_password

router = APIRouter(prefix="/api/admin", tags=["admin"], dependencies=[Depends(require_admin)])


@router.get("/dashboard")
def dashboard(db: Session = Depends(get_db)):
    return analytics_service.admin_overview(db)


def _list(db: Session, role: Role, include_inactive: bool, search: str | None) -> list[UserWithStats]:
    q = select(User).where(User.role == role).order_by(User.full_name)
    if not include_inactive:
        q = q.where(User.is_active)
    if search:
        like = f"%{search.strip()}%"
        q = q.where(User.full_name.ilike(like) | User.email.ilike(like) | User.id_number.ilike(like))
    users = list(db.execute(q).scalars())
    if role == Role.STUDENT:
        counts = dict(db.execute(select(Enrollment.student_id, func.count()).group_by(Enrollment.student_id)).all())
    elif role == Role.ADMIN:
        counts = {}
    else:
        counts = dict(db.execute(select(Course.instructor_id, func.count()).where(Course.is_active)
                                 .group_by(Course.instructor_id)).all())
    return [UserWithStats.model_validate(u).model_copy(update={"course_count": counts.get(u.id, 0)}) for u in users]


def _get(db: Session, user_id: int, role: Role) -> User:
    user = db.get(User, user_id)
    if user is None or user.role != role:
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"{role.value.title()} not found")
    return user


def _ensure_no_active_courses(db: Session, user: User) -> None:
    """An instructor who still teaches active courses cannot be deactivated: ownership must be reassigned first."""
    if user.role != Role.INSTRUCTOR:
        return
    codes = list(db.scalars(select(Course.code).where(Course.instructor_id == user.id, Course.is_active)
                            .order_by(Course.code)))
    if codes:
        raise HTTPException(status.HTTP_409_CONFLICT,
                            f"Reassign this instructor's active courses first: {', '.join(codes)}")


def _ensure_another_active_admin(db: Session, user: User) -> None:
    """There must always be at least one active administrator, or nobody could manage the platform."""
    if user.role != Role.ADMIN:
        return
    others = db.scalar(select(func.count()).select_from(User).where(
        User.role == Role.ADMIN, User.is_active, User.id != user.id))
    if not others:
        raise HTTPException(status.HTTP_409_CONFLICT, "At least one active administrator must remain")


def _update(db: Session, user: User, data: UserUpdate, actor: User) -> User:
    fields = data.model_dump(exclude_unset=True)
    if fields.get("is_active") is False and user.is_active:
        if user.id == actor.id:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "You cannot deactivate your own account")
        _ensure_no_active_courses(db, user)
        _ensure_another_active_admin(db, user)
    if "id_number" in fields:
        number = fields["id_number"] or None
        if number is None and user.role in (Role.INSTRUCTOR, Role.STUDENT) and user.id_number:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "ID / Roll number cannot be removed")
        if number and auth_service.id_number_taken(db, number, exclude_id=user.id):
            raise HTTPException(status.HTTP_409_CONFLICT, "This ID / Roll number is already in use")
        user.id_number = number
    if "email" in fields and fields["email"]:
        if auth_service.email_taken(db, fields["email"], exclude_id=user.id):
            raise HTTPException(status.HTTP_409_CONFLICT, "An account with this email already exists")
        user.email = fields["email"].lower()
    if fields.get("first_name"):
        user_service.set_names(user, first_name=data.first_name, last_name=data.last_name or "")
    elif fields.get("full_name"):
        user_service.set_names(user, full_name=data.full_name)
    if fields.get("password"):
        user.hashed_password = hash_password(fields["password"])
        user.password_changed_at = utcnow()
        # An admin-set password is temporary for everyone except the admin setting their own.
        user.must_change_password = user.id != actor.id
    if fields.get("is_active") is not None and fields["is_active"] != user.is_active:
        user.is_active = fields["is_active"]
        audit(db, actor, "user.activate" if user.is_active else "user.deactivate", "user", user.id)
    changed = sorted(k for k in fields if k not in ("is_active", "password"))
    if changed:
        audit(db, actor, "user.update", "user", user.id, changed=changed)
    if fields.get("password"):
        audit(db, actor, "user.password_set_by_admin", "user", user.id)
    db.commit()
    db.refresh(user)
    return user


def _delete(db: Session, user: User, actor: User) -> Response:
    """Hard-delete users with no academic history; otherwise deactivate to preserve results."""
    if user.id == actor.id:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "You cannot delete your own account")
    _ensure_no_active_courses(db, user)
    has_history = db.execute(select(exists().where(AssessmentAttempt.student_id == user.id))).scalar() or \
        db.execute(select(exists().where(Course.instructor_id == user.id))).scalar()
    has_history = has_history or db.execute(select(exists().where(Enrollment.student_id == user.id))).scalar()
    if has_history:
        user.is_active = False
        audit(db, actor, "user.deactivate", "user", user.id)
    else:
        audit(db, actor, "user.delete", "user", user.id, email=user.email)
        db.delete(user)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


def _make_routes(role: Role, path: str, allow_delete: bool = True):
    @router.get(f"/{path}", response_model=list[UserWithStats], name=f"list_{path}")
    def list_users(include_inactive: bool = False, search: str | None = None, db: Session = Depends(get_db)):
        return _list(db, role, include_inactive, search)

    @router.post(f"/{path}", response_model=UserCreatedOut, status_code=status.HTTP_201_CREATED,
                 name=f"create_{path}")
    def create_user(data: AdminUserCreate, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
        user = auth_service.create_user(db, data, role, actor=admin)
        out = UserCreatedOut.model_validate(user)
        if role in access_code_service.CODE_ROLES:
            # The account's permanent six-digit code, shown to the admin only in this response. The account is
            # already saved; if this fails the admin can assign a code on the Access Codes page.
            out.access_code = access_codes.issue_for(db, user, admin)
            db.commit()
        return out

    @router.get(f"/{path}/{{user_id}}", response_model=UserOut, name=f"get_{path}")
    def get_user(user_id: int, db: Session = Depends(get_db)):
        return _get(db, user_id, role)

    @router.put(f"/{path}/{{user_id}}", response_model=UserOut, name=f"update_{path}")
    def update_user(user_id: int, data: UserUpdate, admin: User = Depends(require_admin),
                    db: Session = Depends(get_db)):
        return _update(db, _get(db, user_id, role), data, admin)

    @router.post(f"/{path}/{{user_id}}/send-setup-link", status_code=status.HTTP_202_ACCEPTED,
                 name=f"setup_link_{path}")
    def send_setup_link(user_id: int, admin: User = Depends(require_admin), db: Session = Depends(get_db)) -> dict:
        """Email the user a single-use link to choose a new password. The admin never sees or sends a password."""
        user = _get(db, user_id, role)
        if not user.is_active:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "Activate the account before sending a link")
        raw = token_service.issue(db, user, TokenPurpose.SETUP)
        audit(db, admin, "user.setup_link_sent", "user", user.id)
        db.commit()
        sent = email_service.password_link(user, token_service.link_for(raw, TokenPurpose.SETUP), "SETUP")
        return {"detail": "Link sent" if sent else "The link was created but the email could not be delivered"}

    if allow_delete:
        @router.delete(f"/{path}/{{user_id}}", status_code=status.HTTP_204_NO_CONTENT, name=f"delete_{path}")
        def delete_user(user_id: int, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
            return _delete(db, _get(db, user_id, role), admin)


_make_routes(Role.STUDENT, "students")
# Administrators are created only by existing administrators (this router requires ADMIN).
# They are deactivated, never deleted, so the audit trail keeps a named actor.
_make_routes(Role.ADMIN, "admins", allow_delete=False)
_make_routes(Role.INSTRUCTOR, "instructors")


@router.get("/audit-logs", response_model=list[AuditLogOut])
def audit_logs(response: Response, action: str | None = None, entity_type: str | None = None,
               actor_id: int | None = None, date_from: date | None = None, date_to: date | None = None,
               page: Page = Depends(page_params), db: Session = Depends(get_db)):
    q = select(AuditLog).order_by(AuditLog.created_at.desc(), AuditLog.id.desc())
    if action:
        q = q.where(AuditLog.action == action)
    if entity_type:
        q = q.where(AuditLog.entity_type == entity_type)
    if actor_id:
        q = q.where(AuditLog.actor_id == actor_id)
    if date_from:
        q = q.where(AuditLog.created_at >= date_from)
    if date_to:
        q = q.where(AuditLog.created_at < date_to + timedelta(days=1))
    return [AuditLogOut(id=a.id, actor_id=a.actor_id, actor_name=a.actor.full_name if a.actor else None,
                        action=a.action, entity_type=a.entity_type, entity_id=a.entity_id, details=a.details,
                        created_at=a.created_at) for a in paginate(db, q, page, response)]
