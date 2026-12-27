
"""Instructor marking of descriptive and coding answers (with an optional AI suggestion). When an attempt has no
answers left to mark, its result becomes final (score, pass/fail and topic scores recalculated)."""

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import settings
from app.database import get_db
from app.dependencies import ensure_instructor_owns_course, require_instructor
from app.models import Answer, Assessment, AssessmentAttempt, AssessmentQuestion, Question, User
from app.services import ai_service, grading_service
from app.services.audit_service import audit

router = APIRouter(prefix="/api/answer-review", tags=["answer review"])


class ReviewItemOut(BaseModel):
    answer_id: int
    attempt_id: int
    assessment_id: int
    assessment_title: str
    student_id: int
    student_name: str
    question_id: int
    question_type: str
    question_text: str
    topic: str
    language: str | None
    model_answer: str
    text_answer: str
    max_marks: int
    review_status: str
    awarded_marks: int | None
    feedback: str
    ai_suggested_marks: int | None
    ai_feedback: str
    submitted_at: datetime | None


class MarkIn(BaseModel):
    marks: int = Field(ge=0, le=100)
    feedback: str = Field(default="", max_length=3000)


def _rows(db: Session, *conds):
    return db.execute(
        select(
            Answer,
            Question,
            AssessmentQuestion.marks,
            Assessment,
            AssessmentAttempt,
            User.full_name
        )
        .join(Question, Question.id == Answer.question_id)
        .join(AssessmentAttempt, AssessmentAttempt.id == Answer.attempt_id)
        .join(Assessment, Assessment.id == AssessmentAttempt.assessment_id)
        .join(
            AssessmentQuestion,
            (AssessmentQuestion.assessment_id == Assessment.id)
            & (AssessmentQuestion.question_id == Question.id)
        )
        .join(User, User.id == AssessmentAttempt.student_id)
        .where(*conds)
        .order_by(AssessmentAttempt.submitted_at, Answer.id)
    ).all()


def _out(row) -> ReviewItemOut:
    ans, q, marks, a, att, name = row

    return ReviewItemOut(
        answer_id=ans.id,
        attempt_id=att.id,
        assessment_id=a.id,
        assessment_title=a.title,
        student_id=att.student_id,
        student_name=name,
        question_id=q.id,
        question_type=q.question_type.value,
        question_text=q.text,
        topic=q.topic,
        language=q.language,
        model_answer=q.model_answer,
        text_answer=ans.text_answer or "",
        max_marks=marks,
        review_status=ans.review_status or "",
        awarded_marks=ans.awarded_marks,
        feedback=ans.feedback,
        ai_suggested_marks=ans.ai_suggested_marks,
        ai_feedback=ans.ai_feedback,
        submitted_at=att.submitted_at
    )


def _owned_answer(db: Session, answer_id: int, user: User):
    rows = _rows(db, Answer.id == answer_id)

    if not rows:
        raise HTTPException(
            status.HTTP_404_NOT_FOUND,
            "Answer not found"
        )

    ensure_instructor_owns_course(db, rows[0][3].course_id, user)

    return rows[0]


@router.get("", response_model=list[ReviewItemOut])
def review_queue(
    course_id: int,
    assessment_id: int | None = None,
    include_reviewed: bool = False,
    user: User = Depends(require_instructor),
    db: Session = Depends(get_db)
):
    ensure_instructor_owns_course(db, course_id, user)

    statuses = ["PENDING", "REVIEWED"] if include_reviewed else ["PENDING"]

    conds = [
        Assessment.course_id == course_id,
        Answer.review_status.in_(statuses)
    ]

    if assessment_id is not None:
        conds.append(Assessment.id == assessment_id)

    return [_out(r) for r in _rows(db, *conds)]


@router.post("/{answer_id}")
def mark(
    answer_id: int,
    data: MarkIn,
    user: User = Depends(require_instructor),
    db: Session = Depends(get_db)
):
    ans, q, max_marks, a, att, _ = _owned_answer(db, answer_id, user)

    if ans.review_status not in ("PENDING", "REVIEWED"):
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "This answer was marked automatically"
        )

    if data.marks > max_marks:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_ENTITY,
            f"Marks must be between 0 and {max_marks}"
        )

    grading_service.lock_attempt(db, att.id)

    ans.awarded_marks = data.marks
    ans.is_correct = data.marks == max_marks
    ans.feedback = data.feedback.strip()
    ans.review_status = "REVIEWED"
    ans.reviewed_by = user.id
    ans.reviewed_at = datetime.now(timezone.utc)

    db.flush()

    result = grading_service.regrade_after_review(db, att)

    audit(
        db,
        user,
        "answer.review",
        "answer",
        ans.id,
        marks=data.marks,
        max_marks=max_marks,
        attempt_id=att.id
    )

    db.commit()

    return {
        "answer_id": ans.id,
        "awarded_marks": ans.awarded_marks,
        "result_final": result.is_final,
        "score": result.score,
        "max_score": result.max_score,
        "percentage": float(result.percentage)
    }


@router.post("/{answer_id}/suggest", response_model=ReviewItemOut)
def suggest(
    answer_id: int,
    user: User = Depends(require_instructor),
    db: Session = Depends(get_db)
):
    row = _owned_answer(db, answer_id, user)

    ans, q, max_marks, *_ = row

    if not settings.OPENAI_API_KEY:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "AI suggestions need OPENAI_API_KEY in backend/.env; "
            "mark the answer yourself using the model answer."
        )

    if not (ans.text_answer or "").strip():
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "The student left this answer empty"
        )

    try:
        marks, feedback = ai_service.suggest_marks(
            question=q.text,
            question_type=q.question_type.value,
            model_answer=q.model_answer,
            student_answer=ans.text_answer,
            max_marks=max_marks,
            language=q.language
        )

    except (ai_service.AIProviderError, ai_service.AIResponseError) as e:
        raise HTTPException(
            status.HTTP_502_BAD_GATEWAY,
            f"{e}. Mark the answer yourself or try again."
        ) from None

    ans.ai_suggested_marks = marks
    ans.ai_feedback = feedback

    db.commit()

    return _out(_owned_answer(db, answer_id, user))
