from datetime import datetime, timezone
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import settings
from app.database import get_db
from app.utils.rate_limit import limiter
from app.dependencies import ensure_course_access, ensure_instructor_owns_course, require_instructor, require_staff
from app.models import (
    Assessment, AssessmentQuestion, AuditLog, Difficulty, Material, Question, QuestionSource, QuestionStatus,
    QuestionType, User,
)
from app.services.question_dedup import find_duplicate, live_questions, text_key
from app.schemas.question import (
    GeneratedPreview, GenerateRequest, GenerateResponse, QuestionCreate, QuestionOut, QuestionUpdate, normalize_question,
)
from app.services import ai_service, content_service
from app.services.audit_service import audit

# Questions an instructor writes (or saves from the assessment builder) are approved on save; generated questions
# are saved as DRAFT and must be approved on the Question Review page before they can be used.
READY = QuestionStatus.APPROVED

router = APIRouter(prefix="/api/questions", tags=["questions"])


def _published_ids(db: Session, question_ids: list[int]) -> set[int]:
    if not question_ids:
        return set()
    return set(db.execute(select(AssessmentQuestion.question_id)
                          .join(Assessment, Assessment.id == AssessmentQuestion.assessment_id)
                          .where(AssessmentQuestion.question_id.in_(question_ids), Assessment.is_published))
               .scalars())


def _first_ids(db: Session, course_ids: set[int]) -> dict[tuple[int, str], int]:
    first: dict[tuple[int, str], int] = {}
    for cid in course_ids:
        for q in sorted(live_questions(db, cid), key=lambda x: x.id):
            first.setdefault((cid, text_key(q.text)), q.id)
    return first


def _out(db: Session, qs: list[Question]) -> list[QuestionOut]:
    pub = _published_ids(db, [q.id for q in qs])
    first = _first_ids(db, {q.course_id for q in qs})

    def dup(q: Question) -> int | None:
        orig = first.get((q.course_id, text_key(q.text)))
        return orig if orig is not None and orig != q.id and q.status != QuestionStatus.REJECTED else None

    return [QuestionOut.model_validate(q).model_copy(update={"in_published_assessment": q.id in pub,
                                                             "duplicate_of": dup(q)}) for q in qs]


def _owned_question(db: Session, question_id: int, user: User) -> Question:
    q = db.get(Question, question_id)
    if q is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Question not found")
    ensure_instructor_owns_course(db, q.course_id, user)
    return q


def _ensure_not_published(db: Session, q: Question, action: str) -> None:
    if _published_ids(db, [q.id]):
        raise HTTPException(status.HTTP_409_CONFLICT, f"Cannot {action} a question used in a published assessment")


def _refuse_duplicate(db: Session, course_id: int, text: str, exclude_id: int | None = None) -> None:
    dup = find_duplicate(db, course_id, text, exclude_id)
    if dup is not None:
        raise HTTPException(status.HTTP_409_CONFLICT,
                            f"This question is already in the course question bank (question #{dup.id}).")


@router.post("/generate", response_model=GenerateResponse, status_code=status.HTTP_201_CREATED)
def generate(data: GenerateRequest, user: User = Depends(require_instructor), db: Session = Depends(get_db)):
    course = ensure_instructor_owns_course(db, data.course_id, user)
    key = f"generate:{user.id}"
    limiter.check(key, settings.GENERATE_MAX_PER_HOUR, 3600,
                  "Question generation limit reached for this hour. Please try again later.")
    limiter.hit(key)
    titles = list(db.execute(select(Material.title).where(Material.course_id == course.id)).scalars())
    source_text, picked = content_service.material_text(db, course.id, data.material_ids)
    if data.material_ids and not picked:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "The selected materials were not found in this course.")
    if data.source_url:
        try:
            page = content_service.fetch_url_text(data.source_url)
        except content_service.ContentError as e:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, str(e)) from None
        source_text = (source_text + "\n\n## Web page\n" + page).strip()[:content_service.MAX_CHARS]
    if (data.material_ids or data.source_url) and not source_text:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY,
                            "No readable text was found in the selected materials or link (scanned PDFs, images and "
                            "videos cannot be read). Choose another source or generate from the topic alone.")
    existing = live_questions(db, course.id)
    # same-topic questions first, so the model sees the ones it is most likely to repeat
    avoid = [q.text for q in existing if q.topic.casefold() == data.topic.casefold()] + \
            [q.text for q in existing if q.topic.casefold() != data.topic.casefold()]
    result = ai_service.generate_questions(course_title=course.title, topic=data.topic,
                                           difficulty=data.difficulty.value, count=data.count,
                                           material_titles=picked or titles, avoid_texts=avoid,
                                           question_type=data.question_type.value, source_text=source_text)
    if not result.questions and result.duplicates:
        raise HTTPException(status.HTTP_409_CONFLICT, "Every generated question is already in the question bank. "
                            "Try a different topic or difficulty.")
    if not result.questions:
        reason = "; ".join(result.errors) or "Online AI returned no usable questions"
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            f"Online AI generation failed: {reason}. No offline questions were generated."
        )
    taken = {text_key(t) for t in avoid}
    fresh = []
    for g in result.questions:
        k = text_key(g.text)
        if k and k not in taken:
            taken.add(k)
            fresh.append(g)
    skipped = len(result.questions) - len(fresh) + result.duplicates
    if not fresh:
        raise HTTPException(status.HTTP_409_CONFLICT, "Every generated question is already in the question bank. "
                            "Try a different topic or difficulty.")
    notice = result.notice
    if skipped:
        notice = (notice + " " if notice else "") + f"{skipped} question(s) were skipped because they are already in the question bank."
    if not data.save:
        # Assessment builder: return previews; they are validated again and saved with the assessment.
        previews = [GeneratedPreview(**g.model_dump(), source=result.source) for g in fresh]
        return GenerateResponse(source=result.source, dropped=result.dropped, notice=notice,
                                duplicates_skipped=skipped, previews=previews)
    source = QuestionSource.AI if result.source == "AI" else QuestionSource.FALLBACK
    saved = []
    for g in fresh:
        q = Question(course_id=course.id, created_by=user.id, **g.model_dump(), status=QuestionStatus.DRAFT,
                     source=source)
        db.add(q)
        saved.append(q)
    db.flush()
    for q in saved:
        audit(db, user, "question.generate", "question", q.id, source=source.value, topic=q.topic)
    db.commit()
    return GenerateResponse(source=result.source, dropped=result.dropped, notice=notice, duplicates_skipped=skipped,
                            questions=_out(db, saved))


@router.get("", response_model=list[QuestionOut])
def list_questions(course_id: int, status_filter: QuestionStatus | None = None, topic: str | None = None,
                   question_type: QuestionType | None = None, difficulty: Difficulty | None = None,
                   source: QuestionSource | None = None, search: str | None = Query(None, max_length=200),
                   user: User = Depends(require_staff), db: Session = Depends(get_db)):
    ensure_course_access(db, course_id, user)
    q = select(Question).where(Question.course_id == course_id).order_by(Question.topic, Question.id)
    if status_filter:
        q = q.where(Question.status == status_filter)
    if topic:
        q = q.where(Question.topic.ilike(topic))
    if question_type:
        q = q.where(Question.question_type == question_type)
    if difficulty:
        q = q.where(Question.difficulty == difficulty)
    if source:
        q = q.where(Question.source == source)
    if search and search.strip():
        like = "%" + search.strip().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
        q = q.where(Question.text.ilike(like, escape="\\") | Question.topic.ilike(like, escape="\\"))
    return _out(db, list(db.execute(q).scalars()))


@router.post("", response_model=QuestionOut, status_code=status.HTTP_201_CREATED)
def create_question(data: QuestionCreate, user: User = Depends(require_instructor), db: Session = Depends(get_db)):
    ensure_instructor_owns_course(db, data.course_id, user)
    _refuse_duplicate(db, data.course_id, data.text)
    q = Question(**data.model_dump(), created_by=user.id, status=READY, source=QuestionSource.MANUAL,
                 reviewed_by=user.id, reviewed_at=datetime.now(timezone.utc))
    db.add(q)
    db.flush()
    audit(db, user, "question.create", "question", q.id)
    db.commit()
    return _out(db, [q])[0]


@router.put("/{question_id}", response_model=QuestionOut)
def update_question(question_id: int, data: QuestionUpdate, user: User = Depends(require_instructor),
                    db: Session = Depends(get_db)):
    q = _owned_question(db, question_id, user)
    _ensure_not_published(db, q, "edit")
    if data.text is not None:
        _refuse_duplicate(db, q.course_id, data.text, exclude_id=q.id)
    merged = {k: getattr(q, k) for k in ("question_type", "options", "correct_option", "accepted_answers",
                                         "model_answer", "language")}
    changes = {k: v for k, v in data.model_dump(exclude_unset=True).items() if v is not None or k == "language"}
    merged.update({k: v for k, v in changes.items() if k in merged})
    try:
        normalize_question(merged)
    except ValueError as e:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, str(e)) from None
    for k, v in {**changes, **merged}.items():
        setattr(q, k, v)
    audit(db, user, "question.update", "question", q.id, fields=sorted(changes))
    db.commit()
    db.refresh(q)
    return _out(db, [q])[0]


@router.delete("/{question_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_question(question_id: int, user: User = Depends(require_instructor), db: Session = Depends(get_db)):
    q = _owned_question(db, question_id, user)
    used = db.execute(select(AssessmentQuestion.question_id).where(AssessmentQuestion.question_id == q.id)).first()
    if used:
        raise HTTPException(status.HTTP_409_CONFLICT,
                            "Question is used in an assessment; remove it from that assessment first")
    audit(db, user, "question.delete", "question", q.id, text=q.text[:120])
    db.delete(q)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# ---- review before publishing -----------------------------------------------------------------------------------

class RejectIn(BaseModel):
    reason: str = Field(default="", max_length=500)


class BulkReviewIn(BaseModel):
    ids: list[int] = Field(min_length=1, max_length=200)
    action: Literal["approve", "reject"]
    reason: str = Field(default="", max_length=500)


class HistoryOut(BaseModel):
    action: str
    description: str
    actor_name: str | None
    details: dict
    created_at: datetime


def _set_review(db: Session, q: Question, user: User, new: QuestionStatus, reason: str = "") -> None:
    if new == QuestionStatus.REJECTED:
        _ensure_not_published(db, q, "reject")
    if new == QuestionStatus.APPROVED and q.status != QuestionStatus.APPROVED:
        _refuse_duplicate(db, q.course_id, q.text, exclude_id=q.id)
    q.status = new
    q.reviewed_by = user.id
    q.reviewed_at = datetime.now(timezone.utc)
    extra = {"reason": reason.strip()} if reason.strip() else {}
    audit(db, user, "question.approve" if new == QuestionStatus.APPROVED else "question.reject", "question", q.id,
          **extra)


@router.post("/{question_id}/approve", response_model=QuestionOut)
def approve_question(question_id: int, user: User = Depends(require_instructor), db: Session = Depends(get_db)):
    q = _owned_question(db, question_id, user)
    _set_review(db, q, user, QuestionStatus.APPROVED)
    db.commit()
    return _out(db, [q])[0]


@router.post("/{question_id}/reject", response_model=QuestionOut)
def reject_question(question_id: int, data: RejectIn | None = None, user: User = Depends(require_instructor),
                    db: Session = Depends(get_db)):
    q = _owned_question(db, question_id, user)
    _set_review(db, q, user, QuestionStatus.REJECTED, (data.reason if data else ""))
    db.commit()
    return _out(db, [q])[0]


@router.post("/bulk-review")
def bulk_review(data: BulkReviewIn, user: User = Depends(require_instructor), db: Session = Depends(get_db)):
    """All or nothing: every id must be the instructor's own question and allowed to change."""
    new = QuestionStatus.APPROVED if data.action == "approve" else QuestionStatus.REJECTED
    qs = [_owned_question(db, i, user) for i in dict.fromkeys(data.ids)]
    for q in qs:
        _set_review(db, q, user, new, data.reason)
    db.commit()
    return {"updated": len(qs)}


@router.post("/{question_id}/regenerate", response_model=QuestionOut)
def regenerate_question(question_id: int, user: User = Depends(require_instructor), db: Session = Depends(get_db)):
    """Replace a draft or rejected question with a new one of the same topic, difficulty and type."""
    q = _owned_question(db, question_id, user)
    _ensure_not_published(db, q, "regenerate")
    if q.status == QuestionStatus.APPROVED:
        raise HTTPException(status.HTTP_409_CONFLICT, "Only draft or rejected questions can be regenerated; "
                            "edit an approved question instead.")
    key = f"generate:{user.id}"
    limiter.check(key, settings.GENERATE_MAX_PER_HOUR, 3600,
                  "Question generation limit reached for this hour. Please try again later.")
    limiter.hit(key)
    course = ensure_instructor_owns_course(db, q.course_id, user)
    avoid = [x.text for x in live_questions(db, q.course_id)] + [q.text]
    result = ai_service.generate_questions(course_title=course.title, topic=q.topic, difficulty=q.difficulty.value,
                                           count=1, material_titles=[], avoid_texts=avoid,
                                           question_type=q.question_type.value)
    if not result.questions:
        raise HTTPException(status.HTTP_409_CONFLICT, result.notice or "No new question could be generated.")
    g = result.questions[0]
    old = q.text
    for k, v in g.model_dump(exclude={"topic", "difficulty", "question_type"}).items():
        setattr(q, k, v)
    q.status = QuestionStatus.DRAFT
    q.source = QuestionSource.AI if result.source == "AI" else QuestionSource.FALLBACK
    q.reviewed_by = q.reviewed_at = None
    audit(db, user, "question.regenerate", "question", q.id, previous_text=old[:300])
    db.commit()
    return _out(db, [q])[0]


@router.get("/{question_id}/history", response_model=list[HistoryOut])
def question_history(question_id: int, user: User = Depends(require_instructor), db: Session = Depends(get_db)):
    q = _owned_question(db, question_id, user)
    rows = db.execute(select(AuditLog, User.full_name).outerjoin(User, User.id == AuditLog.actor_id)
                      .where(AuditLog.entity_type == "question", AuditLog.entity_id == q.id)
                      .order_by(AuditLog.created_at, AuditLog.id)).all()
    return [HistoryOut(action=a.action, description=a.description, actor_name=name, details=a.details or {},
                       created_at=a.created_at) for a, name in rows]
