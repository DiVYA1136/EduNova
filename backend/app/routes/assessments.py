from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.config import settings
from app.database import get_db
from app.dependencies import ensure_course_access, ensure_instructor_owns_course, get_current_user, require_instructor
from app.models import (
    Assessment, AssessmentAttempt, AssessmentQuestion, AttemptStatus, Course, Enrollment, Question, QuestionSource,
    Result, Role, User,
)
from app.routes.questions import READY, _out as question_out
from app.schemas.question import NewQuestionIn
from app.services.audit_service import audit
from app.services.question_dedup import is_usable, live_questions, text_key, unusable_reason
from app.schemas.assessment import (
    AssessmentCreate, AssessmentFields, AssessmentOut, AssessmentSummary, AssessmentUpdate, AttemptOut,
    LastResultBrief, QuestionSelection, StudentAssessmentOut, StudentQuestionOut,
)
from app.schemas.result import SubmissionRow
from app.services import timer_service
from app.utils.helpers import db_now

router = APIRouter(prefix="/api/assessments", tags=["assessments"])


# ---------- helpers ----------

def _attempt_counts(db: Session, ids: list[int]) -> dict[int, int]:
    if not ids:
        return {}
    return dict(db.execute(select(AssessmentAttempt.assessment_id, func.count())
                           .where(AssessmentAttempt.assessment_id.in_(ids))
                           .group_by(AssessmentAttempt.assessment_id)).all())


def _summary(db: Session, items: list[Assessment]) -> list[AssessmentSummary]:
    counts = _attempt_counts(db, [a.id for a in items])
    return [AssessmentSummary.model_validate(a).model_copy(update={
        "course_title": a.course.title, "attempt_count": counts.get(a.id, 0)}) for a in items]


def _full(db: Session, a: Assessment) -> AssessmentOut:
    base = _summary(db, [a])[0]
    return AssessmentOut(**base.model_dump(), questions=question_out(db, [link.question for link in a.question_links]))


def _get(db: Session, assessment_id: int) -> Assessment:
    a = db.get(Assessment, assessment_id)
    if a is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Assessment not found")
    return a


def _owned(db: Session, assessment_id: int, user: User) -> Assessment:
    a = _get(db, assessment_id)
    ensure_instructor_owns_course(db, a.course_id, user)
    return a


def _has_attempts(db: Session, a: Assessment) -> bool:
    return db.execute(select(AssessmentAttempt.id).where(AssessmentAttempt.assessment_id == a.id)).first() is not None


def _set_questions(db: Session, a: Assessment, question_ids: list[int]) -> None:
    if len(set(question_ids)) != len(question_ids):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Duplicate questions selected")
    qs = {q.id: q for q in db.execute(select(Question).where(Question.id.in_(question_ids))).scalars()} \
        if question_ids else {}
    for qid in question_ids:
        q = qs.get(qid)
        if q is None or q.course_id != a.course_id:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, f"Question {qid} does not belong to this course")
        if not is_usable(q):
            raise HTTPException(status.HTTP_400_BAD_REQUEST, unusable_reason(q))
    seen: dict[str, int] = {}
    for qid in question_ids:
        k = text_key(qs[qid].text)
        if k in seen:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, f"Questions {seen[k]} and {qid} are the same question; "
                                "select only one of them")
        seen[k] = qid
    a.question_links.clear()
    db.flush()
    for pos, qid in enumerate(question_ids, start=1):
        a.question_links.append(AssessmentQuestion(question_id=qid, position=pos, marks=qs[qid].marks))


def _label(i: int, nq: NewQuestionIn) -> str:
    short = nq.text if len(nq.text) <= 60 else nq.text[:57] + "..."
    return f'New question {i} ("{short}")'


def _add_new_questions(db: Session, a: Assessment, items: list[NewQuestionIn], user: User) -> list[int]:
    """Validate and save builder questions (Gemini or manual) for this course. Raises before anything is
    committed, so a single bad or duplicate question saves nothing."""
    if not items:
        return []
    bank = {text_key(q.text): q.id for q in live_questions(db, a.course_id)}
    seen: dict[str, int] = {}
    for i, nq in enumerate(items, start=1):
        k = text_key(nq.text)
        if not k:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, f"{_label(i, nq)} has no question text")
        if k in seen:
            raise HTTPException(status.HTTP_409_CONFLICT,
                                f"{_label(i, nq)} is the same as new question {seen[k]}; keep only one of them")
        if k in bank:
            raise HTTPException(status.HTTP_409_CONFLICT, f"{_label(i, nq)} is already in the course question bank "
                                f"(question #{bank[k]}); write a different question")
        seen[k] = i
    ids = []
    for nq in items:
        fields = nq.model_dump(exclude={"source"})
        fields.update(text=nq.text.strip(), explanation=nq.explanation.strip(), topic=nq.topic.strip())
        q = Question(course_id=a.course_id, created_by=user.id, **fields, status=READY,
                     source=QuestionSource(nq.source))
        db.add(q)
        db.flush()
        ids.append(q.id)
    return ids


def _publish_now(db: Session, a: Assessment, user: User) -> None:
    db.flush()
    db.refresh(a)
    if not a.question_links:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Add at least one question before publishing")
    bad = [link.question for link in a.question_links if not is_usable(link.question)]
    if bad:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, unusable_reason(bad[0]))
    now = db_now(db)
    if a.available_until and a.available_until <= now:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "available_until is in the past")
    a.is_published = True
    a.published_at = now
    audit(db, user, "assessment.publish", "assessment", a.id, title=a.title, questions=len(a.question_links))


def _student_view(db: Session, a: Assessment, student: User, now) -> StudentAssessmentOut:
    attempts = db.execute(select(AssessmentAttempt).where(
        AssessmentAttempt.assessment_id == a.id, AssessmentAttempt.student_id == student.id)
        .order_by(AssessmentAttempt.started_at.desc())).scalars().all()
    active = next((x for x in attempts if x.status == AttemptStatus.IN_PROGRESS), None)
    last_res = db.execute(select(Result, AssessmentAttempt.status).join(
        AssessmentAttempt, AssessmentAttempt.id == Result.attempt_id).where(
        Result.assessment_id == a.id, Result.student_id == student.id)
        .order_by(Result.graded_at.desc())).first()
    if active:
        state = "IN_PROGRESS"
    elif a.available_from and now < a.available_from:
        state = "UPCOMING"
    elif len(attempts) >= a.max_attempts:
        state = "COMPLETED"
    elif a.available_until and now >= a.available_until:
        state = "CLOSED"
    else:
        state = "AVAILABLE"
    return StudentAssessmentOut(
        id=a.id, course_id=a.course_id, course_title=a.course.title, title=a.title, description=a.description,
        duration_minutes=a.duration_minutes, passing_percentage=float(a.passing_percentage),
        total_questions=a.total_questions, available_from=a.available_from, available_until=a.available_until,
        max_attempts=a.max_attempts, difficulty=a.difficulty, attempts_used=len(attempts), state=state,
        active_attempt_id=active.id if active else None,
        last_result=LastResultBrief(attempt_id=last_res[0].attempt_id, percentage=float(last_res[0].percentage),
                                    passed=last_res[0].passed, status=last_res[1]) if last_res else None,
    )


def attempt_payload(db: Session, attempt: AssessmentAttempt) -> AttemptOut:
    """Student-facing attempt: questions WITHOUT answers, saved selections, and server-computed time left."""
    now = db_now(db)
    a = attempt.assessment
    return AttemptOut(
        attempt_id=attempt.id, assessment_id=a.id, assessment_title=a.title, status=attempt.status,
        started_at=attempt.started_at, expires_at=attempt.expires_at, server_time=now,
        remaining_seconds=timer_service.remaining_seconds(attempt, now),
        questions=[StudentQuestionOut(id=link.question.id, question_type=link.question.question_type.value,
                                      text=link.question.text, options=link.question.options,
                                      topic=link.question.topic, position=link.position, marks=link.marks,
                                      language=link.question.language) for link in a.question_links],
        saved_answers={str(ans.question_id): (ans.text_answer if ans.text_answer is not None else ans.selected_option)
                       for ans in attempt.answers},
        fullscreen_exits=attempt.fullscreen_exits, fullscreen_max_warnings=settings.FULLSCREEN_MAX_WARNINGS,
    )


# ---------- routes ----------

@router.get("", response_model=list[StudentAssessmentOut] | list[AssessmentSummary])
def list_assessments(course_id: int | None = None, user: User = Depends(get_current_user),
                     db: Session = Depends(get_db)):
    q = select(Assessment).join(Course, Course.id == Assessment.course_id).order_by(Assessment.created_at.desc())
    if course_id is not None:
        ensure_course_access(db, course_id, user)
        q = q.where(Assessment.course_id == course_id)
    if user.role == Role.STUDENT:
        timer_service.finalize_expired_for_student(db, user.id)
        q = q.join(Enrollment, Enrollment.course_id == Course.id).where(
            Enrollment.student_id == user.id, Assessment.is_published, Course.is_active)
        now = db_now(db)
        return [_student_view(db, a, user, now) for a in db.execute(q).scalars()]
    if user.role == Role.INSTRUCTOR:
        q = q.where(Course.instructor_id == user.id)
    return _summary(db, list(db.execute(q).scalars()))


@router.post("", response_model=AssessmentOut, status_code=status.HTTP_201_CREATED)
def create_assessment(data: AssessmentCreate, user: User = Depends(require_instructor), db: Session = Depends(get_db)):
    ensure_instructor_owns_course(db, data.course_id, user)
    a = Assessment(**data.model_dump(exclude={"question_ids", "new_questions", "publish"}), created_by=user.id,
                   is_published=False)
    db.add(a)
    db.flush()
    new_ids = _add_new_questions(db, a, data.new_questions, user)
    _set_questions(db, a, data.question_ids + new_ids)
    sources = [nq.source for nq in data.new_questions]
    audit(db, user, "assessment.create", "assessment", a.id, title=a.title, bank_questions=len(data.question_ids),
          ai_questions=sum(s in ("AI", "FALLBACK") for s in sources), manual_questions=sources.count("MANUAL"))
    if data.publish:
        _publish_now(db, a, user)
    db.commit()
    db.refresh(a)
    return _full(db, a)


@router.get("/{assessment_id}", response_model=StudentAssessmentOut | AssessmentOut)
def get_assessment(assessment_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if user.role == Role.STUDENT:
        a = timer_service.get_student_assessment(db, assessment_id, user)
        timer_service.finalize_expired_for_student(db, user.id)
        return _student_view(db, a, user, db_now(db))
    a = _get(db, assessment_id)
    ensure_course_access(db, a.course_id, user)
    return _full(db, a)


@router.put("/{assessment_id}", response_model=AssessmentOut)
def update_assessment(assessment_id: int, data: AssessmentUpdate, user: User = Depends(require_instructor),
                      db: Session = Depends(get_db)):
    a = _owned(db, assessment_id, user)
    changes = data.model_dump(exclude_unset=True)
    if a.is_published:
        locked = set(changes) - {"available_from", "available_until", "show_answers_after", "description"}
        if locked:
            raise HTTPException(status.HTTP_409_CONFLICT,
                                f"Published assessments cannot change: {', '.join(sorted(locked))}")
        now = db_now(db)
        if a.available_until is not None and a.available_until <= now and "available_until" in changes \
                and (changes["available_until"] is None or changes["available_until"] > a.available_until):
            # Answers may already have been released after close; reopening would allow retakes with the key known.
            raise HTTPException(status.HTTP_409_CONFLICT, "A closed assessment cannot be reopened")
    merged = {f: getattr(a, f) for f in AssessmentFields.model_fields} | changes
    AssessmentFields(**{k: (float(v) if k == "passing_percentage" else v) for k, v in merged.items()})  # validate
    for k, v in changes.items():
        setattr(a, k, v)
    db.commit()
    db.refresh(a)
    return _full(db, a)


@router.put("/{assessment_id}/questions", response_model=AssessmentOut)
def select_questions(assessment_id: int, data: QuestionSelection, user: User = Depends(require_instructor),
                     db: Session = Depends(get_db)):
    a = _owned(db, assessment_id, user)
    if a.is_published:
        raise HTTPException(status.HTTP_409_CONFLICT, "Unpublish the assessment before changing its questions")
    new_ids = _add_new_questions(db, a, data.new_questions, user)
    _set_questions(db, a, data.question_ids + new_ids)
    db.commit()
    db.refresh(a)
    return _full(db, a)


@router.post("/{assessment_id}/publish", response_model=AssessmentOut)
def publish(assessment_id: int, user: User = Depends(require_instructor), db: Session = Depends(get_db)):
    a = _owned(db, assessment_id, user)
    _publish_now(db, a, user)
    db.commit()
    db.refresh(a)
    return _full(db, a)


@router.post("/{assessment_id}/unpublish", response_model=AssessmentOut)
def unpublish(assessment_id: int, user: User = Depends(require_instructor), db: Session = Depends(get_db)):
    a = _owned(db, assessment_id, user)
    if _has_attempts(db, a):
        raise HTTPException(status.HTTP_409_CONFLICT, "Students have already attempted this assessment")
    a.is_published = False
    a.published_at = None
    db.commit()
    db.refresh(a)
    return _full(db, a)


@router.delete("/{assessment_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_assessment(assessment_id: int, user: User = Depends(require_instructor), db: Session = Depends(get_db)):
    a = _owned(db, assessment_id, user)
    if _has_attempts(db, a):
        raise HTTPException(status.HTTP_409_CONFLICT, "Assessments with attempts cannot be deleted")
    db.delete(a)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/{assessment_id}/start", response_model=AttemptOut)
def start(assessment_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if user.role != Role.STUDENT:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Only students can attempt assessments")
    a = timer_service.get_student_assessment(db, assessment_id, user)
    attempt = timer_service.start_attempt(db, a, user)
    return attempt_payload(db, attempt)


@router.get("/{assessment_id}/submissions", response_model=list[SubmissionRow])
def submissions(assessment_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if user.role == Role.STUDENT:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "You do not have permission to perform this action")
    a = _get(db, assessment_id)
    ensure_course_access(db, a.course_id, user, manage=True)
    for att in db.execute(select(AssessmentAttempt).where(
            AssessmentAttempt.assessment_id == a.id, AssessmentAttempt.status == AttemptStatus.IN_PROGRESS)).scalars():
        timer_service.finalize_if_expired(db, att)
    rows = db.execute(select(AssessmentAttempt, User, Result)
                      .join(User, User.id == AssessmentAttempt.student_id)
                      .outerjoin(Result, Result.attempt_id == AssessmentAttempt.id)
                      .where(AssessmentAttempt.assessment_id == a.id)
                      .order_by(AssessmentAttempt.started_at.desc())).all()
    return [SubmissionRow(attempt_id=att.id, student_id=u.id, student_name=u.full_name, student_email=u.email,
                          status=att.status, started_at=att.started_at, submitted_at=att.submitted_at,
                          percentage=float(r.percentage) if r else None, score=r.score if r else None,
                          max_score=r.max_score if r else None, passed=r.passed if r else None,
                          fullscreen_exits=att.fullscreen_exits, auto_submitted_reason=att.auto_submitted_reason)
            for att, u, r in rows]
