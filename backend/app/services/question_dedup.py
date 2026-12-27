"""One rule for "the same question": wording compared without case, punctuation or extra spacing."""
import re

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Question, QuestionStatus

_NON_WORD = re.compile(r"[^\w\s]+", re.UNICODE)
_SPACES = re.compile(r"\s+")


def text_key(text: str) -> str:
    return _SPACES.sub(" ", _NON_WORD.sub(" ", (text or "").casefold())).strip()


def live_questions(db: Session, course_id: int, exclude_id: int | None = None) -> list[Question]:
    """Questions that block a duplicate: everything in the course except REJECTED ones."""
    q = select(Question).where(Question.course_id == course_id, Question.status != QuestionStatus.REJECTED)
    if exclude_id is not None:
        q = q.where(Question.id != exclude_id)
    return list(db.scalars(q))


def is_usable(q: Question) -> bool:
    """Only approved questions can go into an assessment (generated drafts must be reviewed first)."""
    return q.status == QuestionStatus.APPROVED


def unusable_reason(q: Question) -> str:
    if q.status == QuestionStatus.REJECTED:
        return f"Question {q.id} was rejected and cannot be used; only approved questions can be added"
    return f"Question {q.id} is not approved yet; approve it on the Question Review page first"


def find_duplicate(db: Session, course_id: int, text: str, exclude_id: int | None = None) -> Question | None:
    key = text_key(text)
    return next((q for q in live_questions(db, course_id, exclude_id) if text_key(q.text) == key), None)
