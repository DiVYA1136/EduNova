from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.config import settings
from app.database import get_db
from app.dependencies import get_current_user
from app.models import Role, User
from app.schemas.auth import (
    AccessCodeVerify, ChangePasswordRequest, ForgotPasswordRequest, LoginRequest, RegisterRequest, ResetPasswordRequest, TokenResponse,
)
from app.models import TokenPurpose
from app.services import email_service, token_service
from app.services.audit_service import audit
from app.utils.helpers import utcnow
from app.utils.security import hash_password, verify_password
from sqlalchemy import func, select
from app.permissions import ROLE_PERMISSIONS
from app.schemas.user import MeOut, ProfileUpdate, UserOut
from app.services import login_service, user_service
from fastapi import Response
from app.services import auth_service
from app.utils.rate_limit import limiter
from app.services import access_code_service
from app.utils import security
from app.utils.security import create_gate_token, read_gate_token

router = APIRouter(prefix="/api/auth", tags=["auth"])


@router.get("/options")
def options() -> dict:
    """Public: what the sign-in pages should offer."""
    return {"app_name": settings.APP_NAME, "student_registration": settings.ALLOW_STUDENT_REGISTRATION,
            "admin_code_required": settings.ADMIN_CODE_REQUIRED,
            "instructor_code_required": settings.INSTRUCTOR_CODE_REQUIRED}


@router.post("/register", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
def register(data: RegisterRequest, request: Request, db: Session = Depends(get_db)):
    if not settings.ALLOW_STUDENT_REGISTRATION:
        raise HTTPException(status.HTTP_403_FORBIDDEN,
                            "Public registration is closed. Your administrator creates student accounts.")
    user = auth_service.create_user(db, data, Role.STUDENT)
    row = login_service.record(db, request, user_id=user.id, status="SUCCESS", portal="register")
    db.commit()
    return auth_service.issue_token(user, sid=row.login_id)


@router.post("/login", response_model=TokenResponse)
def login(data: LoginRequest, request: Request, db: Session = Depends(get_db)):
    # Failed attempts are counted per client IP + email, so one attacker cannot lock out everyone.
    key = f"login:{request.client.host if request.client else '?'}:{data.email.lower()}"
    try:
        limiter.check(key, settings.LOGIN_MAX_FAILURES, settings.LOGIN_WINDOW_SECONDS,
                      "Too many failed sign-in attempts. Please wait a few minutes and try again.")
    except HTTPException:
        target = db.scalar(select(User.id).where(func.lower(User.email) == data.email.lower()))
        login_service.record(db, request, user_id=target, status="BLOCKED", reason="rate_limited", portal=data.portal)
        db.commit()
        raise
    target = db.scalar(select(User.id).where(func.lower(User.email) == data.email.lower()))
    gate = read_gate_token(data.gate_token)
    portal_role = Role(data.portal) if data.portal else None
    # Admin and instructor pages need a fresh pass from the access-code step, checked before the password so this
    # step reveals nothing about it.
    holder = None
    if portal_role is not None and access_code_service.needs_code(portal_role):
        holder = access_code_service.pass_holder(db, gate, target, portal_role)
        if holder is None:
            _refuse_without_code(db, request, target, gate, data.portal)
    try:
        user = auth_service.authenticate(db, data.email, data.password, data.portal)
    except auth_service.AuthFailure as exc:
        if exc.status_code == status.HTTP_401_UNAUTHORIZED:
            limiter.hit(key)
        login_service.record(db, request, user_id=exc.user_id,
                             status="BLOCKED" if exc.reason == "inactive" else "FAILED", reason=exc.reason,
                             portal=data.portal)
        db.commit()
        raise HTTPException(exc.status_code, exc.detail) from None
    if holder is None and access_code_service.needs_code(user.role):
        # An admin or instructor on another page or none (e.g. a direct API call). Checked only after the password,
        # so an email typed on the student page does not reveal that it belongs to such an account.
        holder = access_code_service.pass_holder(db, gate, user.id, user.role)
        if holder is None:
            _refuse_without_code(db, request, user.id, gate, data.portal)
    if holder is not None:
        holder.gate_nonce = None  # the pass is used up
    limiter.reset(key)
    row = login_service.record(db, request, user_id=user.id, status="SUCCESS", portal=data.portal)
    db.commit()
    return auth_service.issue_token(user, sid=row.login_id)


def _refuse_without_code(db: Session, request: Request, user_id: int | None, gate: dict | None, portal: str | None):
    login_service.record(db, request, user_id=user_id, status="BLOCKED",
                         reason="access_code_missing" if gate is None else "access_code_mismatch", portal=portal)
    db.commit()
    raise HTTPException(status.HTTP_403_FORBIDDEN, "Verify your access code first, then sign in with the account "
                        "it was issued to. A verification lasts 10 minutes and works once.")


def _verify_code(code: str, role: Role, request: Request, db: Session) -> dict:
    """Step 1 of admin and instructor sign-in. Only the socket address is used for rate limiting (headers can be
    forged). Success opens the password page of that account only; nothing here signs anyone in."""
    ip = request.client.host if request.client else "?"
    portal = role.value.lower()
    window = settings.ACCESS_CODE_WINDOW_SECONDS
    try:
        limiter.check(f"code:{ip}", settings.ACCESS_CODE_MAX_FAILURES_PER_IP, window,
                      "Too many incorrect codes. Please wait 15 minutes and try again.")
        limiter.check("code:*", settings.ACCESS_CODE_MAX_FAILURES_TOTAL, window,
                      "Access code verification is temporarily paused. Please try again later.")
    except HTTPException:
        login_service.record(db, request, user_id=None, status="BLOCKED", reason="access_code_rate_limited",
                             portal=portal)
        db.commit()
        raise
    try:
        user, row, nonce = access_code_service.verify(db, code, role)
    except access_code_service.CodeRejected as exc:
        limiter.hit(f"code:{ip}")
        limiter.hit("code:*")
        login_service.record(db, request, user_id=exc.user_id, status="FAILED", reason=exc.reason, portal=portal)
        db.commit()
        raise HTTPException(exc.status_code, exc.detail) from None
    # Recorded as activity, not as a sign-in (it is not one).
    audit(db, user, "user.access_code_verified", "user", user.id, portal=role.value)
    db.commit()
    return {"verified": True, "portal": role.value, "next": access_code_service.NEXT_PAGE[role],
            "gate_token": create_gate_token(user.id, role.value, row.id, nonce),
            "expires_in_minutes": security.GATE_MINUTES}


@router.post("/access-code/verify")
def verify_access_code(data: AccessCodeVerify, request: Request, db: Session = Depends(get_db)) -> dict:
    return _verify_code(data.code, Role(data.portal), request, db)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(request: Request, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Records the sign-out time and ends this session on the server (its token stops working)."""
    sid = getattr(request.state, "sid", None)
    if sid is not None:
        login_service.end_session(db, sid, user.id)
        db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/me", response_model=MeOut)
def me(user: User = Depends(get_current_user)):
    return MeOut.model_validate(user).model_copy(update={"permissions": ROLE_PERMISSIONS[user.role.value]})


_FORGOT_REPLY = "If an active account uses that email, a password reset link has been sent to it."


@router.post("/forgot-password")
def forgot_password(data: ForgotPasswordRequest, request: Request, db: Session = Depends(get_db)) -> dict:
    """Always the same answer, so the endpoint cannot be used to discover which emails have accounts."""
    email = data.email.lower()
    key = f"forgot:{request.client.host if request.client else '?'}:{email}"
    limiter.check(key, settings.FORGOT_MAX_PER_HOUR, 3600, "Too many reset requests. Please try again later.")
    limiter.hit(key)
    user = db.scalar(select(User).where(func.lower(User.email) == email))
    if user is not None and user.is_active:
        raw = token_service.issue(db, user, TokenPurpose.RESET)
        audit(db, user, "user.password_reset_requested", "user", user.id)
        db.commit()
        email_service.password_link(user, token_service.link_for(raw, TokenPurpose.RESET), "RESET", background=True)
    return {"detail": _FORGOT_REPLY}


@router.post("/reset-password")
def reset_password(data: ResetPasswordRequest, db: Session = Depends(get_db)) -> dict:
    """Completes both a password reset and a first-time account setup (same single-use token rules)."""
    user = token_service.consume(db, data.token)
    user.hashed_password = hash_password(data.new_password)
    user.password_changed_at = utcnow()
    user.must_change_password = False  # the user chose this password themselves
    audit(db, user, "user.password_reset", "user", user.id)
    db.commit()
    return {"detail": "Your password has been set. You can sign in now."}


@router.post("/change-password")
def change_password(data: ChangePasswordRequest, request: Request, user: User = Depends(get_current_user),
                    db: Session = Depends(get_db)) -> dict:
    if not verify_password(data.current_password, user.hashed_password):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Your current password is incorrect")
    if verify_password(data.new_password, user.hashed_password):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Choose a password different from your current one")
    user.hashed_password = hash_password(data.new_password)
    user.password_changed_at = utcnow()
    user.must_change_password = False
    audit(db, user, "user.password_change", "user", user.id)
    db.commit()
    db.refresh(user)
    # Older sessions (other devices) stop working; this one continues with a fresh token.
    return {"detail": "Password changed",
            **auth_service.issue_token(user, sid=getattr(request.state, "sid", None)).model_dump(mode="json")}


@router.put("/me", response_model=UserOut)
def update_me(data: ProfileUpdate, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Self-service profile edit. Only the display name; role, email and active flag are admin-only."""
    if data.first_name:
        user_service.set_names(user, first_name=data.first_name, last_name=data.last_name or "")
    else:
        user_service.set_names(user, full_name=data.full_name)
    db.commit()
    db.refresh(user)
    return user


@router.post("/refresh", response_model=TokenResponse)
def refresh(request: Request, user: User = Depends(get_current_user)):
    """Issue a fresh token for a still-valid session (sliding expiry). Expired, signed-out or deactivated sessions
    get 401. The new token belongs to the same session (same login_history row)."""
    return auth_service.issue_token(user, sid=getattr(request.state, "sid", None))
