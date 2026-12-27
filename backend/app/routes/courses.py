from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy import exists, func, select, update
from app.utils.helpers import utcnow
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import ensure_course_access, get_course_or_404, get_current_user, require_admin
from app.models import (
    Assessment, AssessmentAttempt, Assignment, AssignmentSubmission, Course, Enrollment, Material, Role, User,
)
from app.services.audit_service import audit
from app.services.enrollment_service import record_direct_enrollment
from app.schemas.course import (
    AssignInstructor, CourseCreate, CourseOut, CourseUpdate, EnrolledStudent, EnrollRequest,
)

router = APIRouter(prefix="/api/courses", tags=["courses"])


def _counts(db: Session, course_ids: list[int]) -> dict[int, dict]:
    out = {cid: {"student_count": 0, "material_count": 0, "assessment_count": 0} for cid in course_ids}
    if not course_ids:
        return out
    for model, key in ((Enrollment, "student_count"), (Material, "material_count"), (Assessment, "assessment_count")):
        rows = db.execute(select(model.course_id, func.count()).where(model.course_id.in_(course_ids))
                          .group_by(model.course_id)).all()
        for cid, n in rows:
            out[cid][key] = n
    return out


def _out(db: Session, courses: list[Course]) -> list[CourseOut]:
    counts = _counts(db, [c.id for c in courses])
    return [CourseOut.model_validate(c).model_copy(update=counts[c.id]) for c in courses]


def _validate_instructor(db: Session, instructor_id: int | None) -> None:
    if instructor_id is None:
        return
    inst = db.get(User, instructor_id)
    if inst is None or inst.role != Role.INSTRUCTOR or not inst.is_active:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "instructor_id must reference an active instructor")


@router.get("", response_model=list[CourseOut])
def list_courses(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    q = select(Course).order_by(Course.code)
    if user.role == Role.INSTRUCTOR:
        q = q.where(Course.instructor_id == user.id, Course.is_active)
    elif user.role == Role.STUDENT:
        q = q.join(Enrollment, Enrollment.course_id == Course.id).where(
            Enrollment.student_id == user.id, Course.is_active)
    return _out(db, list(db.execute(q).scalars()))


@router.post("", response_model=CourseOut, status_code=status.HTTP_201_CREATED)
def create_course(data: CourseCreate, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    if db.execute(select(Course.id).where(func.upper(Course.code) == data.code)).first():
        raise HTTPException(status.HTTP_409_CONFLICT, f"Course code {data.code} already exists")
    _validate_instructor(db, data.instructor_id)
    course = Course(**data.model_dump(), created_by=admin.id)
    if course.instructor_id:
        course.instructor_assigned_at = utcnow()
    db.add(course)
    db.flush()
    audit(db, admin, "course.create", "course", course.id, code=course.code, title=course.title,
          instructor_id=course.instructor_id, is_published=course.is_published)
    db.commit()
    db.refresh(course)
    return _out(db, [course])[0]


@router.get("/{course_id}", response_model=CourseOut)
def get_course(course_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    course = ensure_course_access(db, course_id, user)
    if user.role == Role.STUDENT:  # remember when the student last opened this course (course progress view)
        db.execute(update(Enrollment).where(Enrollment.student_id == user.id, Enrollment.course_id == course_id)
                   .values(last_accessed_at=utcnow()))
        db.commit()
    return _out(db, [course])[0]


@router.put("/{course_id}", response_model=CourseOut)
def update_course(course_id: int, data: CourseUpdate, admin: User = Depends(require_admin),
                  db: Session = Depends(get_db)):
    course = get_course_or_404(db, course_id)
    changed = []
    for k, v in data.model_dump(exclude_unset=True).items():
        if getattr(course, k) != v:
            setattr(course, k, v)
            changed.append(k)
    if changed:
        audit(db, admin, "course.update", "course", course.id, changed=sorted(changed))
    db.commit()
    db.refresh(course)
    return _out(db, [course])[0]


@router.delete("/{course_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_course(course_id: int, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    """Courses with any academic history (enrollments, attempts, assignment submissions) are archived
    (deactivated) so that history is never lost. Only an unused course is really deleted."""
    course = get_course_or_404(db, course_id)
    has_history = db.execute(select(exists().where(
        AssessmentAttempt.assessment_id == Assessment.id, Assessment.course_id == course_id))).scalar() or \
        db.execute(select(exists().where(Enrollment.course_id == course_id))).scalar() or \
        db.execute(select(exists().where(AssignmentSubmission.assignment_id == Assignment.id,
                                         Assignment.course_id == course_id))).scalar()
    if has_history:
        course.is_active = False
        audit(db, admin, "course.archive", "course", course.id, code=course.code)
    else:
        audit(db, admin, "course.delete", "course", course.id, code=course.code)
        db.delete(course)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.put("/{course_id}/instructor", response_model=CourseOut)
def assign_instructor(course_id: int, data: AssignInstructor, admin: User = Depends(require_admin),
                      db: Session = Depends(get_db)):
    course = get_course_or_404(db, course_id)
    _validate_instructor(db, data.instructor_id)
    previous = course.instructor_id
    course.instructor_id = data.instructor_id
    if data.instructor_id != previous:
        course.instructor_assigned_at = utcnow() if data.instructor_id else None
    audit(db, admin, "course.assign_instructor", "course", course.id, previous_instructor_id=previous,
          instructor_id=data.instructor_id)
    if data.instructor_id and data.instructor_id != previous:
        from app.services.notification_service import notify
        notify(db, [data.instructor_id], "course.assigned", f"You were assigned to {course.code}",
               f"You now teach {course.title}.", f"/instructor/courses/{course.id}")
    db.commit()
    db.refresh(course)
    return _out(db, [course])[0]


@router.get("/{course_id}/enrollments", response_model=list[EnrolledStudent])
def list_enrollments(course_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if user.role == Role.STUDENT:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "You do not have permission to perform this action")
    ensure_course_access(db, course_id, user)
    rows = db.execute(select(User.id, User.full_name, User.email, Enrollment.created_at)
                      .join(Enrollment, Enrollment.student_id == User.id)
                      .where(Enrollment.course_id == course_id).order_by(User.full_name)).all()
    return [EnrolledStudent(id=r[0], full_name=r[1], email=r[2], enrolled_at=r[3]) for r in rows]


@router.post("/{course_id}/enrollments", response_model=list[EnrolledStudent])
def enroll_students(course_id: int, data: EnrollRequest, admin: User = Depends(require_admin),
                    db: Session = Depends(get_db)):
    course = get_course_or_404(db, course_id)
    ids = set(data.student_ids)
    students = db.execute(select(User).where(User.id.in_(ids))).scalars().all()
    if len(students) != len(ids) or any(s.role != Role.STUDENT for s in students):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "All student_ids must reference student accounts")
    existing = set(db.execute(select(Enrollment.student_id).where(
        Enrollment.course_id == course_id, Enrollment.student_id.in_(ids))).scalars())
    for sid in ids - existing:
        db.add(Enrollment(student_id=sid, course_id=course_id))
        record_direct_enrollment(db, admin, sid, course)
    db.commit()
    return list_enrollments(course_id, admin, db)


@router.delete("/{course_id}/enrollments/{student_id}", status_code=status.HTTP_204_NO_CONTENT)
def unenroll(course_id: int, student_id: int, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    enr = db.execute(select(Enrollment).where(Enrollment.course_id == course_id,
                                              Enrollment.student_id == student_id)).scalar_one_or_none()
    if enr is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Enrollment not found")
    db.delete(enr)
    audit(db, admin, "enrollment.remove", "course", course_id, student_id=student_id)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
