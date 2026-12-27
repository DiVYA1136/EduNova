from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import ensure_course_access, get_current_user, require_student
from app.models import Role, User
from app.schemas.content import CourseProgress, StudentProgressRow
from app.services import progress_service

router = APIRouter(prefix="/api/progress", tags=["progress"])


@router.get("/me", response_model=list[CourseProgress])
def my_progress(user: User = Depends(require_student), db: Session = Depends(get_db)):
    return progress_service.my_progress(db, user)


@router.get("/course/{course_id}", response_model=list[StudentProgressRow])
def course_progress(course_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if user.role == Role.STUDENT:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "You do not have permission to perform this action")
    return progress_service.course_students(db, ensure_course_access(db, course_id, user, manage=True))
