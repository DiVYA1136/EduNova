"""Attempt lifecycle (status, answer autosave, submit) and results."""
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import ensure_course_access, get_current_user, require_student
from app.models import Answer, Assessment, AssessmentAttempt, AttemptStatus, Course, Result, Role, User
from app.config import settings
from app.schemas.assessment import AnswerIn, AttemptStatusOut, FullscreenExitIn, FullscreenExitOut, SubmitRequest
from app.schemas.result import ResultBrief, ResultOut
from app.services import grading_service, timer_service
from app.utils.helpers import db_now

router = APIRouter(prefix="/api", tags=["attempts & results"])


def _own_attempt(db: Session, attempt_id: int, student: User) -> AssessmentAttempt:
    attempt = db.get(AssessmentAttempt, attempt_id)
    if attempt is None or attempt.student_id != student.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Attempt not found")
    return attempt


@router.get("/attempts/{attempt_id}/status", response_model=AttemptStatusOut)
def attempt_status(attempt_id: int, user: User = Depends(require_student), db: Session = Depends(get_db)):
    attempt = _own_attempt(db, attempt_id, user)
    timer_service.finalize_if_expired(db, attempt)
    now = db_now(db)
    answered = db.execute(select(func.count(Answer.id)).where(
        Answer.attempt_id == attempt.id,
        Answer.selected_option.is_not(None) | (func.length(func.trim(func.coalesce(Answer.text_answer, ""))) > 0)
    )).scalar_one()
    return AttemptStatusOut(
        attempt_id=attempt.id, status=attempt.status, expires_at=attempt.expires_at, server_time=now,
        remaining_seconds=timer_service.remaining_seconds(attempt, now), answered_count=answered,
        total_questions=attempt.assessment.total_questions,
        result_available=attempt.status != AttemptStatus.IN_PROGRESS,
    )


@router.put("/attempts/{attempt_id}/answers")
def save_answer(attempt_id: int, data: AnswerIn, user: User = Depends(require_student),
                db: Session = Depends(get_db)):
    _own_attempt(db, attempt_id, user)
    attempt = grading_service.lock_attempt(db, attempt_id)   # serialise with a concurrent submit
    if attempt.status != AttemptStatus.IN_PROGRESS:
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "This attempt has already been submitted")
    if timer_service.is_expired(attempt, db_now(db), grace=True):
        db.rollback()
        timer_service.finalize_if_expired(db, attempt)
        raise HTTPException(status.HTTP_409_CONFLICT, "Time is up; the attempt has been submitted automatically")
    grading_service.upsert_answers(db, attempt, [data])
    db.commit()
    return {"saved": True, "question_id": data.question_id, "selected_option": data.selected_option,
            "text_answer": data.text_answer}


EXIT_DEBOUNCE_SECONDS = 2  # Alt+Tab fires "left full screen" and "page hidden" together: one exit


@router.post("/attempts/{attempt_id}/fullscreen-exit", response_model=FullscreenExitOut)
def fullscreen_exit(attempt_id: int, data: FullscreenExitIn, user: User = Depends(require_student),
                    db: Session = Depends(get_db)):
    """Record that the student left full screen. Exits beyond FULLSCREEN_MAX_WARNINGS submit the attempt here,
    on the server, with the answers sent along (which cover any autosave still in flight)."""
    _own_attempt(db, attempt_id, user)
    attempt = grading_service.lock_attempt(db, attempt_id)
    if attempt.status != AttemptStatus.IN_PROGRESS:
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "This attempt has already been submitted")
    now = db_now(db)
    limit = settings.FULLSCREEN_MAX_WARNINGS
    recent = attempt.last_fullscreen_exit_at and (now - attempt.last_fullscreen_exit_at).total_seconds() < EXIT_DEBOUNCE_SECONDS
    if not recent:
        attempt.fullscreen_exits += 1
    attempt.last_fullscreen_exit_at = now
    auto = attempt.fullscreen_exits > limit
    if auto:
        attempt.auto_submitted_reason = "FULLSCREEN_EXITS"
    exits = attempt.fullscreen_exits
    db.commit()
    if auto:
        grading_service.grade_attempt(db, attempt_id, submitted_answers=data.answers or None)
    return FullscreenExitOut(attempt_id=attempt_id, exits=exits, warnings_left=max(0, limit - exits),
                             auto_submitted=auto)


@router.post("/attempts/{attempt_id}/submit", response_model=ResultOut)
def submit(attempt_id: int, data: SubmitRequest, user: User = Depends(require_student),
           db: Session = Depends(get_db)):
    _own_attempt(db, attempt_id, user)
    outcome = grading_service.grade_attempt(db, attempt_id, submitted_answers=data.answers)
    return grading_service.build_result_out(db, outcome.result, staff=False, outcome=outcome)


@router.get("/results/me", response_model=list[ResultBrief])
def my_results(user: User = Depends(require_student), db: Session = Depends(get_db)):
    timer_service.finalize_expired_for_student(db, user.id)
    rows = db.execute(select(Result, AssessmentAttempt.status, Assessment.title, Course.id, Course.title)
                      .join(AssessmentAttempt, AssessmentAttempt.id == Result.attempt_id)
                      .join(Assessment, Assessment.id == Result.assessment_id)
                      .join(Course, Course.id == Assessment.course_id)
                      .where(Result.student_id == user.id).order_by(Result.graded_at.desc())).all()
    return [ResultBrief(attempt_id=r.attempt_id, assessment_id=r.assessment_id, assessment_title=title,
                        course_id=cid, course_title=ctitle, status=st, percentage=float(r.percentage),
                        passed=r.passed, is_final=r.is_final, score=r.score, max_score=r.max_score, graded_at=r.graded_at)
            for r, st, title, cid, ctitle in rows]


@router.get("/results/{attempt_id}", response_model=ResultOut)
def result_detail(attempt_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    attempt = db.get(AssessmentAttempt, attempt_id)
    if attempt is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Result not found")
    if user.role == Role.STUDENT:
        if attempt.student_id != user.id:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Result not found")
        timer_service.finalize_if_expired(db, attempt)
        staff = False
    else:
        ensure_course_access(db, attempt.assessment.course_id, user, manage=True)
        staff = True
    result = db.execute(select(Result).where(Result.attempt_id == attempt.id)).scalar_one_or_none()
    if result is None:
        raise HTTPException(status.HTTP_409_CONFLICT, "This attempt is still in progress")
    return grading_service.build_result_out(db, result, staff=staff)
