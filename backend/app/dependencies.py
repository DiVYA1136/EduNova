from app.utils.security import password_version
"""Authentication, role-based authorization and ownership checks shared by all routes."""
from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Course, Enrollment, Role, User
from app.utils.security import decode_access_token

_bearer = HTTPBearer(auto_error=False)


# While an account still has an admin-issued temporary password, only these endpoints work.
PASSWORD_CHANGE_ALLOWED = {("GET", "/api/auth/me"), ("POST", "/api/auth/change-password"),
                           ("POST", "/api/auth/refresh"), ("POST", "/api/auth/logout")}
PASSWORD_CHANGE_REQUIRED = "You must change your temporary password before continuing"


def get_current_user(
    request: Request,
    creds: HTTPAuthorizationCredentials | None = Depends(_bearer), db: Session = Depends(get_db),
) -> User:
    unauthorized = HTTPException(
        status.HTTP_401_UNAUTHORIZED, "Not authenticated", headers={"WWW-Authenticate": "Bearer"}
    )
    if creds is None:
        raise unauthorized
    payload = decode_access_token(creds.credentials)
    if not payload or not str(payload.get("sub", "")).isdigit():
        raise unauthorized
    user = db.get(User, int(payload["sub"]))
    if user is None or not user.is_active:
        raise unauthorized
    if user.password_changed_at is not None and payload.get("pwv") != password_version(user.password_changed_at):
        # Issued for an earlier password (or before tokens carried a password version): sign in again.
        raise unauthorized
    sid = payload.get("sid")
    if sid is not None:
        from app.services import login_service
        if not isinstance(sid, int) or login_service.is_ended(db, sid):
            raise unauthorized  # this session was signed out
    request.state.sid = sid
    if user.must_change_password and (request.method, request.url.path) not in PASSWORD_CHANGE_ALLOWED:
        raise HTTPException(status.HTTP_403_FORBIDDEN, PASSWORD_CHANGE_REQUIRED)
    return user


def require_roles(*roles: Role):
    def _dep(user: User = Depends(get_current_user)) -> User:
        if user.role not in roles:
            raise HTTPException(status.HTTP_403_FORBIDDEN, "You do not have permission to perform this action")
        return user

    return _dep


require_admin = require_roles(Role.ADMIN)
require_instructor = require_roles(Role.INSTRUCTOR)
require_student = require_roles(Role.STUDENT)
require_staff = require_roles(Role.ADMIN, Role.INSTRUCTOR)


def get_course_or_404(db: Session, course_id: int) -> Course:
    course = db.get(Course, course_id)
    if course is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Course not found")
    return course


def is_enrolled(db: Session, student_id: int, course_id: int) -> bool:
    return db.execute(
        select(Enrollment.id).where(Enrollment.student_id == student_id, Enrollment.course_id == course_id)
    ).first() is not None


def ensure_course_access(db: Session, course_id: int, user: User, *, manage: bool = False) -> Course:
    """Admin: any course. Instructor: only assigned courses. Student: only enrolled (and never manage)."""
    course = get_course_or_404(db, course_id)
    if user.role == Role.ADMIN:
        return course
    if user.role == Role.INSTRUCTOR and course.instructor_id == user.id:
        return course
    if user.role == Role.STUDENT and not manage and course.is_active and is_enrolled(db, user.id, course_id):
        return course
    raise HTTPException(status.HTTP_403_FORBIDDEN, "You do not have access to this course")


def ensure_instructor_owns_course(db: Session, course_id: int, user: User) -> Course:
    """Strict: the course must be assigned to this instructor (admins do not author content)."""
    course = get_course_or_404(db, course_id)
    if user.role != Role.INSTRUCTOR or course.instructor_id != user.id:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "This course is not assigned to you")
    return course
