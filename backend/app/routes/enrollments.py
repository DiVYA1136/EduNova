"""Course catalog and enrollment requests."""
from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy import distinct, func, or_, select
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import get_current_user, require_admin, require_student
from app.models import Course, Difficulty, EnrollmentRequest, EnrollmentStatus, Role, User
from app.routes.courses import _out
from app.schemas.course import CatalogCourse
from app.schemas.enrollment import EnrollmentDecision, EnrollmentRequestCreate, EnrollmentRequestOut
from app.services import enrollment_service
from app.utils.pagination import Page, page_params, paginate

catalog_router = APIRouter(prefix="/api/catalog", tags=["catalog"])
router = APIRouter(prefix="/api/enrollment-requests", tags=["enrollments"])


@catalog_router.get("", response_model=list[CatalogCourse])
def catalog(response: Response, q: str | None = Query(None, max_length=100), category: str | None = None,
            instructor_id: int | None = None, difficulty: Difficulty | None = None,
            page: Page = Depends(page_params), user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Published, active courses. Browsing never enrolls anyone."""
    query = select(Course).where(Course.is_published, Course.is_active).order_by(Course.title, Course.id)
    if q:
        like = f"%{q.strip()}%"
        query = query.where(or_(Course.title.ilike(like), Course.code.ilike(like), Course.description.ilike(like)))
    if category:
        query = query.where(Course.category == category)
    if instructor_id:
        query = query.where(Course.instructor_id == instructor_id)
    if difficulty:
        query = query.where(Course.difficulty == difficulty)
    courses = paginate(db, query, page, response)
    statuses: dict[int, EnrollmentStatus] = {}
    if user.role == Role.STUDENT and courses:
        ids = [c.id for c in courses]
        for cid, st in db.execute(select(EnrollmentRequest.course_id, EnrollmentRequest.status)
                                  .where(EnrollmentRequest.student_id == user.id, EnrollmentRequest.course_id.in_(ids))
                                  .order_by(EnrollmentRequest.created_at, EnrollmentRequest.id)):
            statuses[cid] = st  # latest wins
        for cid in ids:
            if enrollment_service.is_enrolled(db, user.id, cid):
                statuses[cid] = EnrollmentStatus.APPROVED
    return [CatalogCourse(**o.model_dump(), enrollment_status=statuses.get(o.id)) for o in _out(db, courses)]


@catalog_router.get("/categories", response_model=list[str])
def categories(_: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return list(db.scalars(select(distinct(Course.category)).where(Course.is_published, Course.is_active,
                                                                   Course.category != "").order_by(Course.category)))


def _out_req(db: Session, reqs: list[EnrollmentRequest]) -> list[EnrollmentRequestOut]:
    return [EnrollmentRequestOut(
        id=r.id, student_id=r.student_id, student_name=r.student.full_name, student_email=r.student.email,
        course_id=r.course_id, course_code=r.course.code, course_title=r.course.title, status=r.status,
        message=r.message, decision_note=r.decision_note, decided_at=r.decided_at, created_at=r.created_at)
        for r in reqs]


@router.get("", response_model=list[EnrollmentRequestOut])
def list_requests(response: Response, status_: EnrollmentStatus | None = Query(None, alias="status"),
                  course_id: int | None = None, student_id: int | None = None, q: str | None = Query(None, max_length=100),
                  page: Page = Depends(page_params), user: User = Depends(get_current_user),
                  db: Session = Depends(get_db)):
    """Admin: all. Instructor: requests for their own courses (read-only). Student: their own."""
    query = (select(EnrollmentRequest).join(Course, Course.id == EnrollmentRequest.course_id)
             .join(User, User.id == EnrollmentRequest.student_id)
             .order_by(EnrollmentRequest.created_at.desc(), EnrollmentRequest.id.desc()))
    if user.role == Role.INSTRUCTOR:
        query = query.where(Course.instructor_id == user.id)
    elif user.role == Role.STUDENT:
        query = query.where(EnrollmentRequest.student_id == user.id)
    if status_:
        query = query.where(EnrollmentRequest.status == status_)
    if course_id:
        query = query.where(EnrollmentRequest.course_id == course_id)
    if student_id:
        query = query.where(EnrollmentRequest.student_id == student_id)
    if q:
        like = f"%{q.strip()}%"
        query = query.where(or_(User.full_name.ilike(like), User.email.ilike(like), Course.code.ilike(like),
                                Course.title.ilike(like)))
    return _out_req(db, paginate(db, query, page, response))


@router.get("/pending-count")
def pending_count(user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> dict:
    query = select(func.count()).select_from(EnrollmentRequest).join(Course).where(
        EnrollmentRequest.status == EnrollmentStatus.PENDING)
    if user.role == Role.INSTRUCTOR:
        query = query.where(Course.instructor_id == user.id)
    elif user.role == Role.STUDENT:
        query = query.where(EnrollmentRequest.student_id == user.id)
    return {"pending": db.scalar(query)}


@router.post("", response_model=EnrollmentRequestOut, status_code=status.HTTP_201_CREATED)
def request_enrollment(data: EnrollmentRequestCreate, user: User = Depends(require_student),
                       db: Session = Depends(get_db)):
    return _out_req(db, [enrollment_service.create_request(db, user, data.course_id, data.message)])[0]


@router.post("/{request_id}/approve", response_model=EnrollmentRequestOut)
def approve(request_id: int, data: EnrollmentDecision | None = None, admin: User = Depends(require_admin),
            db: Session = Depends(get_db)):
    return _out_req(db, [enrollment_service.approve(db, admin, request_id, data.note if data else "")])[0]


@router.post("/{request_id}/reject", response_model=EnrollmentRequestOut)
def reject(request_id: int, data: EnrollmentDecision | None = None, admin: User = Depends(require_admin),
           db: Session = Depends(get_db)):
    return _out_req(db, [enrollment_service.reject(db, admin, request_id, data.note if data else "")])[0]


@router.post("/{request_id}/cancel", response_model=EnrollmentRequestOut)
def cancel(request_id: int, user: User = Depends(require_student), db: Session = Depends(get_db)):
    if user.role != Role.STUDENT:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Only students can cancel their requests")
    return _out_req(db, [enrollment_service.cancel(db, user, request_id)])[0]
