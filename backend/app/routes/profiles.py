"""Role profiles (admin / instructor / student schemas), profile photos and login history."""
import os
import uuid

from fastapi import APIRouter, Depends, File, HTTPException, Response, UploadFile, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import get_current_user, require_admin
from app.models import LoginHistory, Role, StudentProfile, User
from app.schemas.profile import ProfileIn
from app.services import material_service, user_service
from app.services.audit_service import audit
from app.utils.validators import validate_upload

router = APIRouter(tags=["profiles"])

IMAGE_TYPES = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg"}
MAX_IMAGE_BYTES = 2 * 1024 * 1024
_COMMON = ("phone_number", "created_at", "updated_at")
_ROLE_FIELDS = {
    Role.ADMIN: ("designation", "department"),
    Role.INSTRUCTOR: ("qualification", "specialization", "designation", "department", "bio", "joining_date"),
    Role.STUDENT: ("registration_number", "date_of_birth", "gender", "address", "qualification", "department",
                   "academic_year", "registration_date"),
}


def _last_login(db: Session, user_id: int):
    return db.scalar(select(func.max(LoginHistory.login_time)).where(
        LoginHistory.user_id == user_id, LoginHistory.login_status == "SUCCESS"))


def profile_out(db: Session, user: User) -> dict:
    """Same columns as the role's *_profile view (admin.admin_profile, instructor.instructor_profile, …)."""
    p = user_service.get_or_create_profile(db, user)
    out = {"role": user.role.value, user_service.PROFILE_KEYS[user.role]: user.id, "user_id": user.id,
           "first_name": user.first_name, "last_name": user.last_name, "full_name": user.full_name,
           "email": user.email, "account_status": "ACTIVE" if user.is_active else "INACTIVE",
           "profile_image": f"/api/users/{user.id}/profile-image" if p.profile_image else None,
           "last_login": _last_login(db, user.id)}
    out.update({k: getattr(p, k) for k in _COMMON + _ROLE_FIELDS[user.role]})
    if user.role == Role.STUDENT:
        out["roll_number"] = user.id_number
    elif user.role == Role.INSTRUCTOR:
        out["instructor_code"] = user.id_number
        out["experience"] = out["experience_years"] = p.experience_years
    return out


def _apply(db: Session, user: User, data: ProfileIn, allowed: set[str], actor: User) -> dict:
    fields = data.model_dump(exclude_unset=True)
    p = user_service.get_or_create_profile(db, user)
    if "first_name" in fields or "last_name" in fields:
        user_service.set_names(user, first_name=data.first_name, last_name=data.last_name)
    elif fields.get("full_name"):
        user_service.set_names(user, full_name=data.full_name)
    changed = []
    for k, v in fields.items():
        if k in allowed and getattr(p, k) != v:
            if isinstance(v, str):
                v = v.strip()
            if k == "registration_number" and v:
                clash = db.scalar(select(StudentProfile.student_id).where(
                    func.upper(StudentProfile.registration_number) == v, StudentProfile.student_id != user.id))
                if clash:
                    raise HTTPException(status.HTTP_409_CONFLICT, "This registration number is already in use")
            setattr(p, k, v if v != "" or k in ("bio", "address") else None)
            changed.append(k)
    if changed or {"first_name", "last_name", "full_name"} & fields.keys():
        audit(db, actor, "user.profile_update", "user", user.id, changed=sorted(set(changed) | (
            {"name"} if {"first_name", "last_name", "full_name"} & fields.keys() else set())))
    db.commit()
    db.refresh(user)
    return profile_out(db, user)


@router.get("/api/auth/me/profile")
def my_profile(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    out = profile_out(db, user)
    db.commit()  # persists a lazily created profile row
    return out


@router.put("/api/auth/me/profile")
def update_my_profile(data: ProfileIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return _apply(db, user, data, user_service.SELF_EDITABLE[user.role], user)


@router.post("/api/auth/me/profile-image")
def upload_profile_image(file: UploadFile = File(...), user: User = Depends(get_current_user),
                         db: Session = Depends(get_db)):
    data = file.file.read(MAX_IMAGE_BYTES + 1)
    ext = os.path.splitext(file.filename or "")[1].lower()
    if ext not in IMAGE_TYPES:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Profile photo must be a PNG or JPEG image")
    if len(data) > MAX_IMAGE_BYTES:
        raise HTTPException(status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, "Profile photo must be 2 MB or smaller")
    validate_upload(file.filename or "", len(data), data[:8])  # empty file / content must match the extension
    p = user_service.get_or_create_profile(db, user)
    old, key = p.profile_image, f"profiles/{user.id}/{uuid.uuid4().hex}{ext}"
    storage = material_service.get_storage()
    storage.save(key, data, IMAGE_TYPES[ext])
    p.profile_image = key
    try:
        db.commit()
    except Exception:
        db.rollback()
        storage.delete(key)
        raise
    if old:
        storage.delete(old)
    return profile_out(db, user)


@router.delete("/api/auth/me/profile-image", status_code=status.HTTP_204_NO_CONTENT)
def delete_profile_image(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    p = user_service.get_or_create_profile(db, user)
    old, p.profile_image = p.profile_image, None
    db.commit()
    if old:
        material_service.get_storage().delete(old)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/api/users/{user_id}/profile-image")
def profile_image(user_id: int, _: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Any signed-in user may see a profile photo (as on any class roster); nothing else is exposed."""
    target = db.get(User, user_id)
    model = user_service.PROFILE_MODELS.get(target.role) if target else None
    p = db.get(model, user_id) if model else None
    if p is None or not p.profile_image:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No profile photo")
    ext = os.path.splitext(p.profile_image)[1].lower()
    return Response(content=material_service.get_storage().read(p.profile_image), media_type=IMAGE_TYPES.get(ext),
                    headers={"X-Content-Type-Options": "nosniff", "Cache-Control": "private, max-age=300"})


def _login_row(r: LoginHistory, email: str | None = None, name: str | None = None, role: str | None = None) -> dict:
    return {"login_id": r.login_id, "user_id": r.user_id, "email": email, "full_name": name, "role": role,
            "login_time": r.login_time, "logout_time": r.logout_time, "login_status": r.login_status,
            "failure_reason": r.failure_reason, "portal": r.portal,
            "ip_address": str(r.ip_address) if r.ip_address else None, "user_agent": r.user_agent}


@router.get("/api/auth/me/logins")
def my_logins(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = db.scalars(select(LoginHistory).where(LoginHistory.user_id == user.id)
                      .order_by(LoginHistory.login_time.desc(), LoginHistory.login_id.desc()).limit(20))
    return [_login_row(r) for r in rows]


@router.get("/api/admin/users/{user_id}/profile")
def admin_get_profile(user_id: int, _: User = Depends(require_admin), db: Session = Depends(get_db)):
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "User not found")
    out = profile_out(db, user)
    db.commit()
    return out


@router.put("/api/admin/users/{user_id}/profile")
def admin_update_profile(user_id: int, data: ProfileIn, admin: User = Depends(require_admin),
                         db: Session = Depends(get_db)):
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "User not found")
    return _apply(db, user, data, user_service.ADMIN_EDITABLE[user.role], admin)


@router.get("/api/admin/login-history")
def login_history(user_id: int | None = None, login_status: str | None = None, limit: int = 50, offset: int = 0,
                  _: User = Depends(require_admin), db: Session = Depends(get_db)):
    limit, offset = max(1, min(limit, 200)), max(0, offset)
    conds = []
    if user_id is not None:
        conds.append(LoginHistory.user_id == user_id)
    if login_status:
        conds.append(LoginHistory.login_status == login_status.upper())
    total = db.scalar(select(func.count()).select_from(LoginHistory).where(*conds))
    rows = db.execute(select(LoginHistory, User.email, User.full_name, User.role)
                      .outerjoin(User, User.id == LoginHistory.user_id).where(*conds)
                      .order_by(LoginHistory.login_time.desc(), LoginHistory.login_id.desc())
                      .limit(limit).offset(offset)).all()
    return {"total": total, "items": [_login_row(r, e, n, ro.value if ro else None) for r, e, n, ro in rows]}
