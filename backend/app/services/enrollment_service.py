"""Enrollment requests: request, approve, reject, cancel. Approval creates the access (Enrollment) row."""
from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models import Course, Enrollment, EnrollmentRequest, EnrollmentStatus, User
from app.services.audit_service import audit
from app.services.notification_service import notify
from app.utils.helpers import db_now


def is_enrolled(db: Session, student_id: int, course_id: int) -> bool:
    return db.scalar(select(Enrollment.id).where(Enrollment.student_id == student_id,
                                                 Enrollment.course_id == course_id)) is not None


def create_request(db: Session, student: User, course_id: int, message: str) -> EnrollmentRequest:
    course = db.get(Course, course_id)
    if course is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Course not found")
    if not (course.is_active and course.is_published):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "This course is not open for enrollment")
    if is_enrolled(db, student.id, course_id):
        raise HTTPException(status.HTTP_409_CONFLICT, "You are already enrolled in this course")
    req = EnrollmentRequest(student_id=student.id, course_id=course_id, message=message.strip())
    db.add(req)
    try:
        db.flush()  # the partial unique index rejects a second PENDING request
    except IntegrityError:
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "You already have a pending request for this course")
    # Only the instructor assigned to this course is told about the request.
    notify(db, [course.instructor_id], "enrollment.requested", f"New enrollment request for {course.code}",
           f"{student.full_name} asked to join {course.title}.", "/instructor/enrollments")
    db.commit()
    return req


def _locked_pending(db: Session, request_id: int) -> EnrollmentRequest:
    req = db.scalar(select(EnrollmentRequest).where(EnrollmentRequest.id == request_id).with_for_update())
    if req is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Enrollment request not found")
    if req.status != EnrollmentStatus.PENDING:
        raise HTTPException(status.HTTP_409_CONFLICT, f"This request is already {req.status.value.lower()}")
    return req


def approve(db: Session, admin: User, request_id: int, note: str) -> EnrollmentRequest:
    req = _locked_pending(db, request_id)
    course = db.get(Course, req.course_id)
    student = db.get(User, req.student_id)
    if not student.is_active:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "The student account is deactivated")
    if not is_enrolled(db, req.student_id, req.course_id):
        db.add(Enrollment(student_id=req.student_id, course_id=req.course_id))
    req.status, req.decision_note, req.decided_by, req.decided_at = EnrollmentStatus.APPROVED, note.strip(), admin.id, db_now(db)
    notify(db, [req.student_id], "enrollment.approved", f"Enrollment approved: {course.code}",
           f"You can now open {course.title}.", f"/student/courses/{course.id}")
    audit(db, admin, "enrollment.approve", "enrollment_request", req.id, student_id=req.student_id,
          course_id=req.course_id)
    db.commit()
    return req


def reject(db: Session, admin: User, request_id: int, note: str) -> EnrollmentRequest:
    req = _locked_pending(db, request_id)
    course = db.get(Course, req.course_id)
    req.status, req.decision_note, req.decided_by, req.decided_at = EnrollmentStatus.REJECTED, note.strip(), admin.id, db_now(db)
    notify(db, [req.student_id], "enrollment.rejected", f"Enrollment request declined: {course.code}",
           note.strip() or f"Your request to join {course.title} was declined.", "/student/catalog")
    audit(db, admin, "enrollment.reject", "enrollment_request", req.id, student_id=req.student_id,
          course_id=req.course_id)
    db.commit()
    return req


def cancel(db: Session, student: User, request_id: int) -> EnrollmentRequest:
    req = db.scalar(select(EnrollmentRequest).where(EnrollmentRequest.id == request_id,
                                                    EnrollmentRequest.student_id == student.id).with_for_update())
    if req is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Enrollment request not found")
    if req.status != EnrollmentStatus.PENDING:
        raise HTTPException(status.HTTP_409_CONFLICT, "Only a pending request can be cancelled")
    req.status, req.decided_at = EnrollmentStatus.CANCELLED, db_now(db)
    db.commit()
    return req


def record_direct_enrollment(db: Session, admin: User, student_id: int, course: Course) -> None:
    """Admin enrolled a student directly: keep the history consistent and tell the student."""
    now = db_now(db)
    db.add(EnrollmentRequest(student_id=student_id, course_id=course.id, status=EnrollmentStatus.APPROVED,
                             decision_note="Enrolled by an administrator", decided_by=admin.id, decided_at=now))
    notify(db, [student_id], "enrollment.approved", f"You were enrolled in {course.code}",
           f"An administrator enrolled you in {course.title}.", f"/student/courses/{course.id}")
    audit(db, admin, "enrollment.add", "course", course.id, student_id=student_id)
