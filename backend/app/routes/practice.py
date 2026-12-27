"""Student self-practice: a quiz drawn from the course's question bank, with an explanation
after every answer. Scored on the server (first answer per question counts); not part of course grades."""
import random
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import ensure_course_access, require_student
from app.models.enums import CHOICE_TYPES
from app.models import Difficulty, PracticeAnswer, PracticeSession, Question, QuestionStatus, User
from app.services.question_dedup import text_key
from app.utils.helpers import db_now

router = APIRouter(prefix="/api/practice", tags=["practice"])


class StartIn(BaseModel):
    course_id: int
    topic: str = Field(default="", max_length=120)
    count: int = Field(default=10, ge=1, le=30)


class AnswerIn(BaseModel):
    question_id: int
    selected_option: int = Field(ge=0, le=3)


class PracticeQuestion(BaseModel):
    id: int
    text: str
    options: list[str]
    topic: str
    difficulty: Difficulty


class SessionOut(BaseModel):
    id: int
    course_id: int
    topic: str
    total: int
    questions: list[PracticeQuestion]


class AnswerOut(BaseModel):
    question_id: int
    correct: bool
    correct_option: int
    explanation: str
    score: int
    answered: int
    total: int


class SessionSummary(BaseModel):
    id: int
    course_id: int
    course_code: str
    topic: str
    total: int
    correct: int
    percentage: float
    created_at: datetime
    completed_at: datetime | None


def _pct(c: int, t: int) -> float:
    return round(100.0 * c / t, 1) if t else 0.0


def _summary(s: PracticeSession) -> SessionSummary:
    return SessionSummary(id=s.id, course_id=s.course_id, course_code=s.course.code, topic=s.topic, total=s.total,
                          correct=s.correct, percentage=_pct(s.correct, s.total), created_at=s.created_at,
                          completed_at=s.completed_at)


def _approved(course_id: int):
    """Practice uses approved questions that can be marked instantly (multiple choice and true/false)."""
    return select(Question).where(Question.course_id == course_id, Question.status == QuestionStatus.APPROVED,
                                  Question.question_type.in_(list(CHOICE_TYPES)))


@router.get("/topics")
def topics(course_id: int = Query(...), user: User = Depends(require_student), db: Session = Depends(get_db)) -> list[dict]:
    ensure_course_access(db, course_id, user)
    rows = db.execute(select(Question.topic, func.count()).where(Question.course_id == course_id,
                                                                 Question.status == QuestionStatus.APPROVED,
                                                                 Question.question_type.in_(list(CHOICE_TYPES)))
                      .group_by(Question.topic).order_by(Question.topic)).all()
    return [{"topic": t, "questions": n} for t, n in rows]


@router.post("/start", response_model=SessionOut, status_code=status.HTTP_201_CREATED)
def start(data: StartIn, user: User = Depends(require_student), db: Session = Depends(get_db)):
    ensure_course_access(db, data.course_id, user)
    q = _approved(data.course_id)
    if data.topic:
        q = q.where(Question.topic == data.topic)
    pool, seen = [], set()
    for x in db.scalars(q.order_by(Question.id)):  # one question per wording
        if text_key(x.text) not in seen:
            seen.add(text_key(x.text))
            pool.append(x)
    if not pool:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "There are no practice questions for this choice yet")
    picked = random.sample(pool, min(data.count, len(pool)))
    s = PracticeSession(student_id=user.id, course_id=data.course_id, topic=data.topic, total=len(picked), correct=0,
                        question_ids=[x.id for x in picked])
    db.add(s)
    db.commit()
    db.refresh(s)
    return SessionOut(id=s.id, course_id=s.course_id, topic=s.topic, total=s.total, questions=[
        PracticeQuestion(id=x.id, text=x.text, options=x.options, topic=x.topic, difficulty=x.difficulty) for x in picked])


def _own(db: Session, session_id: int, user: User, lock: bool = False) -> PracticeSession:
    q = select(PracticeSession).where(PracticeSession.id == session_id, PracticeSession.student_id == user.id)
    s = db.scalar(q.with_for_update() if lock else q)
    if s is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Practice session not found")
    return s


@router.post("/{session_id}/answer", response_model=AnswerOut)
def answer(session_id: int, data: AnswerIn, user: User = Depends(require_student), db: Session = Depends(get_db)):
    s = _own(db, session_id, user, lock=True)
    if s.completed_at is not None:
        raise HTTPException(status.HTTP_409_CONFLICT, "This practice session is finished")
    if data.question_id not in s.question_ids:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "That question is not part of this practice session")
    question = db.get(Question, data.question_id)
    existing = db.scalar(select(PracticeAnswer).where(PracticeAnswer.session_id == s.id,
                                                      PracticeAnswer.question_id == question.id))
    if existing is None:
        existing = PracticeAnswer(session_id=s.id, question_id=question.id, selected_option=data.selected_option,
                                  is_correct=data.selected_option == question.correct_option)
        db.add(existing)
        if existing.is_correct:
            s.correct += 1
        try:
            db.commit()
        except IntegrityError:
            db.rollback()
            existing = db.scalar(select(PracticeAnswer).where(PracticeAnswer.session_id == s.id,
                                                              PracticeAnswer.question_id == question.id))
            s = _own(db, session_id, user)
    answered = db.scalar(select(func.count()).select_from(PracticeAnswer).where(PracticeAnswer.session_id == s.id))
    return AnswerOut(question_id=question.id, correct=existing.is_correct, correct_option=question.correct_option,
                     explanation=question.explanation, score=s.correct, answered=answered, total=s.total)


@router.post("/{session_id}/finish", response_model=SessionSummary)
def finish(session_id: int, user: User = Depends(require_student), db: Session = Depends(get_db)):
    s = _own(db, session_id, user, lock=True)
    if s.completed_at is None:
        s.completed_at = db_now(db)
        db.commit()
        db.refresh(s)
    return _summary(s)


@router.get("/history")
def history(course_id: int | None = None, user: User = Depends(require_student), db: Session = Depends(get_db)) -> dict:
    q = select(PracticeSession).where(PracticeSession.student_id == user.id, PracticeSession.completed_at.is_not(None))
    if course_id:
        q = q.where(PracticeSession.course_id == course_id)
    rows = list(db.scalars(q.order_by(PracticeSession.completed_at.desc(), PracticeSession.id.desc()).limit(100)))
    total_q = sum(r.total for r in rows)
    total_c = sum(r.correct for r in rows)
    return {"sessions": [_summary(r).model_dump(mode="json") for r in rows],
            "summary": {"sessions": len(rows), "questions": total_q, "correct": total_c,
                        "average_percentage": _pct(total_c, total_q)}}
