from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.config import settings
from app.services.audit_service import audit
from app.services.notification_service import notify_admins
import secrets

from app.models import Role, TokenPurpose, User
from app.services import email_service, token_service
from app.schemas.auth import TokenResponse
from app.schemas.user import UserCreate, UserOut
from app.services import user_service
from app.utils.security import create_access_token, hash_password, verify_password, password_version


def email_taken(db: Session, email: str, exclude_id: int | None = None) -> bool:
    q = select(User.id).where(func.lower(User.email) == email.lower())
    if exclude_id:
        q = q.where(User.id != exclude_id)
    return db.execute(q).first() is not None


def id_number_taken(db: Session, number: str, exclude_id: int | None = None) -> bool:
    q = select(User.id).where(User.id_number == number.upper())
    if exclude_id:
        q = q.where(User.id != exclude_id)
    return db.execute(q).first() is not None


_DUPLICATE_EMAIL = "An account with this email already exists"
_DUPLICATE_NUMBER = "This ID / Roll number is already in use"
_ID_REQUIRED_ROLES = (Role.INSTRUCTOR, Role.STUDENT)


def create_user(db: Session, data: UserCreate, role: Role, actor: User | None = None, bootstrap: bool = False) -> User:
    """actor=None means public self-registration (always a STUDENT; admins are told about it).
    The role always comes from the caller (the route), never from the request body. bootstrap=True is used only by
    the one-time first-admin setup, which checks the server's token and that no admin exists first; it returns the
    account unsaved (flushed) so the caller commits it together with its access code."""
    if actor is None and role != Role.STUDENT and not bootstrap:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Only students can register themselves")
    number = getattr(data, "id_number", None)
    if role in _ID_REQUIRED_ROLES and not number:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "ID / Roll number is required")
    if email_taken(db, data.email):
        raise HTTPException(status.HTTP_409_CONFLICT, _DUPLICATE_EMAIL)
    if number and id_number_taken(db, number):
        raise HTTPException(status.HTTP_409_CONFLICT, _DUPLICATE_NUMBER)
    # No password (admin-created account): store an unusable random hash until the setup link is used.
    password = data.password or secrets.token_urlsafe(32)
    user = User(email=data.email.lower(), hashed_password=hash_password(password),
                role=role, id_number=number or None,
                # A password chosen by an admin is temporary; the user must replace it at first sign-in.
                must_change_password=bool(actor is not None and data.password))
    if data.first_name:
        user_service.set_names(user, first_name=data.first_name, last_name=data.last_name or "")
    else:
        user_service.set_names(user, full_name=data.full_name)
    db.add(user)
    try:
        db.flush()
        user_service.get_or_create_profile(db, user)
    except IntegrityError:  # two requests raced past the checks above; the unique indexes decide
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "An account with this email or ID / Roll number already exists")
    if bootstrap:  # the setup route audits, issues the code and commits everything in one transaction
        return user
    if actor is not None:
        audit(db, actor, "user.create", "user", user.id, role=role.value, email=user.email)
    else:
        audit(db, user, "user.register", "user", user.id, role=role.value)
        notify_admins(db, "user.registered", "New student registration",
                      f"{user.full_name} ({user.email}) created a student account.", "/admin/students")
    setup_link = None
    if not data.password:
        setup_link = token_service.link_for(token_service.issue(db, user, TokenPurpose.SETUP), TokenPurpose.SETUP)
    db.commit()
    db.refresh(user)
    # After commit: a mail failure never undoes the account. The email never contains a password.
    email_service.welcome(user, setup_link, temporary_password=user.must_change_password)
    return user


_PORTAL_NAMES = {Role.ADMIN: "administrators", Role.INSTRUCTOR: "instructors", Role.STUDENT: "students"}
_PORTAL_PATHS = {Role.ADMIN: "/admin/login", Role.INSTRUCTOR: "/instructor/login", Role.STUDENT: "/login"}


class AuthFailure(HTTPException):
    """A refused sign-in, with the reason recorded in login history (never shown beyond the normal message)."""

    def __init__(self, code: int, detail: str, reason: str, user_id: int | None):
        super().__init__(code, detail)
        self.reason, self.user_id = reason, user_id


def authenticate(db: Session, email: str, password: str, portal: str | None = None) -> User:
    user = db.execute(select(User).where(func.lower(User.email) == email.lower())).scalar_one_or_none()
    if not user:
        raise AuthFailure(status.HTTP_401_UNAUTHORIZED, "Invalid email or password", "unknown_email", None)
    if not verify_password(password, user.hashed_password):
        raise AuthFailure(status.HTTP_401_UNAUTHORIZED, "Invalid email or password", "bad_password", user.id)
    if not user.is_active:
        raise AuthFailure(status.HTTP_403_FORBIDDEN, "This account has been deactivated", "inactive", user.id)
    if portal is not None and user.role != Role(portal):
        # Only reached with the correct password, so it reveals nothing to someone guessing.
        raise AuthFailure(status.HTTP_403_FORBIDDEN,
                            f"This sign-in page is for {_PORTAL_NAMES[Role(portal)]}. "
                            f"Please use the {user.role.value.lower()} sign-in page ({_PORTAL_PATHS[user.role]}).",
                          "wrong_portal", user.id)
    return user


def issue_token(user: User, sid: int | None = None) -> TokenResponse:
    return TokenResponse(
        access_token=create_access_token(user.id, user.role.value, sid=sid,
                                         pwv=password_version(user.password_changed_at)),
        expires_in=settings.JWT_EXPIRE_MINUTES * 60,
        user=UserOut.model_validate(user),
    )
