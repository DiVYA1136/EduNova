"""Server-authoritative assessment timer.

* started_at / expires_at are set from PostgreSQL now() when the attempt is created and never change.
* Remaining time is always computed on the server: expires_at - now(). The browser only displays it.
* Refreshing calls /start again, which returns the same in-progress attempt (same expires_at).
* Expired attempts are finalized lazily on any access (status, start, answer save, submit, listings),
  so no background worker is needed and a sleeping server cannot miss an expiry.
"""
import math
from datetime import datetime, timedelta

from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.config import settings
from app.dependencies import is_enrolled
from app.models import Assessment, AssessmentAttempt, AttemptStatus, Course, User
from app.utils.helpers import db_now


def remaining_seconds(attempt: AssessmentAttempt, now: datetime) -> int:
    if attempt.status != AttemptStatus.IN_PROGRESS:
        return 0
    return max(0, math.ceil((attempt.expires_at - now).total_seconds()))


def is_expired(attempt: AssessmentAttempt, now: datetime, grace: bool = False) -> bool:
    limit = attempt.expires_at + timedelta(seconds=settings.SUBMIT_GRACE_SECONDS if grace else 0)
    return now > limit


def finalize_if_expired(db: Session, attempt: AssessmentAttempt) -> bool:
    """Grade an in-progress attempt whose time (plus the submit grace) ran out.

    The grace is the same one submit and autosave allow, so the grade never depends on which request arrives first.
    Returns True if this call (or a racing one) finalized it.
    """
    if attempt.status != AttemptStatus.IN_PROGRESS:
        return False
    if not is_expired(attempt, db_now(db), grace=True):
        return False
    from app.services.grading_service import grade_attempt
    grade_attempt(db, attempt.id, submitted_answers=None)
    db.refresh(attempt)
    return True


def finalize_expired_for_student(db: Session, student_id: int) -> None:
    expired = db.execute(select(AssessmentAttempt).where(
        AssessmentAttempt.student_id == student_id, AssessmentAttempt.status == AttemptStatus.IN_PROGRESS,
        AssessmentAttempt.expires_at < func.now() - timedelta(seconds=settings.SUBMIT_GRACE_SECONDS))).scalars().all()
    for a in expired:
        finalize_if_expired(db, a)


def availability_error(assessment: Assessment, now: datetime) -> str | None:
    if assessment.available_from and now < assessment.available_from:
        return "This assessment is not open yet"
    if assessment.available_until and now >= assessment.available_until:
        return "This assessment is closed"
    return None


def get_student_assessment(db: Session, assessment_id: int, student: User) -> Assessment:
    """A published assessment in an active course the student is enrolled in (404/403 otherwise)."""
    a = db.get(Assessment, assessment_id)
    if a is None or not a.is_published:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Assessment not found")
    course = db.get(Course, a.course_id)
    if not course or not course.is_active or not is_enrolled(db, student.id, a.course_id):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "You are not enrolled in this course")
    return a


def start_attempt(db: Session, assessment: Assessment, student: User) -> AssessmentAttempt:
    existing = db.execute(select(AssessmentAttempt).where(
        AssessmentAttempt.assessment_id == assessment.id, AssessmentAttempt.student_id == student.id,
        AssessmentAttempt.status == AttemptStatus.IN_PROGRESS)).scalar_one_or_none()
    if existing:
        if not finalize_if_expired(db, existing):
            return existing                   # resume: same attempt, same deadline
        # Time ran out while the student was away (e.g. a reload after the auto-submit failed). Show that result
        # instead of silently opening (and spending) another attempt; a new attempt needs an explicit start.
        raise HTTPException(status.HTTP_409_CONFLICT, {
            "message": "Time ran out on this attempt; your saved answers were submitted.",
            "attempt_id": existing.id,
        })

    now = db_now(db)
    err = availability_error(assessment, now)
    if err:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, err)
    if not assessment.question_links:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "This assessment has no questions")
    used = db.execute(select(func.count(AssessmentAttempt.id)).where(
        AssessmentAttempt.assessment_id == assessment.id, AssessmentAttempt.student_id == student.id)).scalar_one()
    if used >= assessment.max_attempts:
        raise HTTPException(status.HTTP_409_CONFLICT, "You have no attempts remaining for this assessment")

    expires = now + timedelta(minutes=assessment.duration_minutes)
    if assessment.available_until and expires > assessment.available_until:
        expires = assessment.available_until      # an attempt never outlives the assessment window
    attempt = AssessmentAttempt(assessment_id=assessment.id, student_id=student.id, started_at=now,
                                expires_at=expires, status=AttemptStatus.IN_PROGRESS)
    db.add(attempt)
    try:
        db.commit()
    except IntegrityError:
        # Two "start" requests raced; the partial unique index let only one through. Return that one.
        db.rollback()
        attempt = db.execute(select(AssessmentAttempt).where(
            AssessmentAttempt.assessment_id == assessment.id, AssessmentAttempt.student_id == student.id,
            AssessmentAttempt.status == AttemptStatus.IN_PROGRESS)).scalar_one()
    db.refresh(attempt)
    return attempt
