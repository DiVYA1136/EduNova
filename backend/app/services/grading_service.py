"""Automatic, server-side grading with idempotent, race-safe finalization.

grade_attempt() locks the attempt row (SELECT ... FOR UPDATE). Concurrent submits queue on that lock;
the first grades and commits, the rest see a finalized attempt and return the stored result unchanged.
results.attempt_id is UNIQUE as a second line of defence.
"""
from collections import OrderedDict
from dataclasses import dataclass

from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from app.models import Answer, Assessment, AssessmentAttempt, AttemptStatus, Result
from app.models.enums import CHOICE_TYPES
from app.schemas.assessment import AnswerIn
from app.services import recommendation_service
from app.utils.helpers import db_now, round2


@dataclass
class GradeOutcome:
    result: Result
    already_finalized: bool
    late_answers_ignored: bool


def lock_attempt(db: Session, attempt_id: int) -> AssessmentAttempt:
    attempt = db.execute(select(AssessmentAttempt).where(AssessmentAttempt.id == attempt_id).with_for_update()
                         .execution_options(populate_existing=True)).scalar_one_or_none()
    if attempt is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Attempt not found")
    return attempt


def _check_answer(q, a: AnswerIn) -> tuple[int | None, str | None]:
    """The (selected_option, text_answer) to store for this question type; 400 for an answer of the wrong kind."""
    t = q.question_type.value
    if t in CHOICE_TYPES:
        if a.text_answer not in (None, ""):
            raise HTTPException(status.HTTP_400_BAD_REQUEST, f"Question {q.id} needs a choice, not a written answer")
        if a.selected_option is not None and a.selected_option >= len(q.options):
            raise HTTPException(status.HTTP_400_BAD_REQUEST, f"Question {q.id} has no option {a.selected_option}")
        return a.selected_option, None
    if a.selected_option is not None:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, f"Question {q.id} needs a written answer")
    return None, a.text_answer


def upsert_answers(db: Session, attempt: AssessmentAttempt, answers: list[AnswerIn]) -> None:
    questions = {link.question_id: link.question for link in attempt.assessment.question_links}
    rows = []
    for a in answers:
        q = questions.get(a.question_id)
        if q is None:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, f"Question {a.question_id} is not part of this assessment")
        rows.append((a.question_id, *_check_answer(q, a)))
    for qid, selected, text_answer in rows:
        stmt = pg_insert(Answer).values(attempt_id=attempt.id, question_id=qid, selected_option=selected,
                                        text_answer=text_answer)
        stmt = stmt.on_conflict_do_update(constraint="uq_answer_attempt_question",
                                          set_={"selected_option": selected, "text_answer": text_answer,
                                                "updated_at": db_now(db)})
        db.execute(stmt)


def normalise(text: str | None) -> str:
    """Comparison form of a written answer: case, surrounding/extra spaces and trailing punctuation ignored."""
    t = " ".join((text or "").split()).casefold()
    return t.rstrip(".,;:!?").strip()


def has_answer(ans: Answer | None) -> bool:
    return ans is not None and (ans.selected_option is not None or bool((ans.text_answer or "").strip()))


def mark_answer(q, ans: Answer, max_marks: int) -> None:
    """Set is_correct / awarded_marks / review_status for one answer at submission (reviewed answers are kept)."""
    t = q.question_type.value
    if ans.review_status == "REVIEWED":
        return
    if not has_answer(ans):
        ans.is_correct, ans.awarded_marks, ans.review_status = False, 0, "AUTO"
        return
    if t in CHOICE_TYPES:
        ok = ans.selected_option == q.correct_option
    elif t in ("FILL_BLANK", "SHORT_ANSWER"):
        ok = normalise(ans.text_answer) in {normalise(x) for x in q.accepted_answers}
    else:                                    # descriptive / coding: the instructor decides
        ans.is_correct, ans.awarded_marks, ans.review_status = None, None, "PENDING"
        return
    ans.is_correct, ans.awarded_marks, ans.review_status = ok, (max_marks if ok else 0), "AUTO"


def _compute(db: Session, attempt: AssessmentAttempt, assessment: Assessment, *, mark: bool = True) -> dict:
    """Totals for an attempt. mark=True marks the answers first (at submission); False only re-adds the marks
    (after the instructor reviewed an answer). Pending answers count as 0 until reviewed."""
    links = assessment.question_links
    answers = {a.question_id: a for a in db.execute(
        select(Answer).where(Answer.attempt_id == attempt.id)).scalars()}
    correct = incorrect = unanswered = score = max_score = pending = 0
    topics: "OrderedDict[str, list[int]]" = OrderedDict()   # topic -> [correct, total, earned, possible]
    for link in links:
        q = link.question
        ans = answers.get(q.id)
        if ans is None:                          # store unanswered as an explicit wrong answer row for analytics
            ans = Answer(attempt_id=attempt.id, question_id=q.id, selected_option=None)
            db.add(ans)
        if mark:
            mark_answer(q, ans, link.marks)
        earned = min(ans.awarded_marks or 0, link.marks)
        full = ans.review_status != "PENDING" and earned == link.marks and has_answer(ans)
        max_score += link.marks
        score += earned
        bucket = topics.setdefault(q.topic, [0, 0, 0, 0])
        bucket[1] += 1
        bucket[2] += earned
        bucket[3] += link.marks
        if ans.review_status == "PENDING":
            # counted with the incorrect answers (0 marks so far) so the totals add up; pending_reviews tells the UI
            pending += 1
            incorrect += 1
        elif not has_answer(ans):
            unanswered += 1
        elif full:
            correct += 1
            bucket[0] += 1
        else:
            incorrect += 1
    percentage = round2(100 * score / max_score) if max_score else 0.0
    return {
        "total_questions": len(links), "correct_count": correct, "incorrect_count": incorrect,
        "unanswered_count": unanswered, "score": score, "max_score": max_score, "percentage": percentage,
        "passed": percentage >= float(assessment.passing_percentage), "is_final": pending == 0,
        # percentage = share of the topic's marks earned (equals the share of correct answers for 1-mark questions)
        "topic_breakdown": [{"topic": t, "correct": c, "total": n, "marks": e, "max_marks": p,
                             "percentage": round2(100 * e / p) if p else 0.0}
                            for t, (c, n, e, p) in topics.items()],
    }


def pending_reviews(db: Session, attempt_id: int) -> int:
    return db.scalar(select(func.count()).select_from(Answer).where(
        Answer.attempt_id == attempt_id, Answer.review_status == "PENDING")) or 0


def regrade_after_review(db: Session, attempt: AssessmentAttempt) -> Result:
    """Re-add the marks once the instructor has marked an answer; the result becomes final when none are pending."""
    result = db.execute(select(Result).where(Result.attempt_id == attempt.id).with_for_update()).scalar_one()
    computed = _compute(db, attempt, attempt.assessment, mark=False)
    for k, v in computed.items():
        setattr(result, k, v)
    if result.is_final:
        result.graded_at = db_now(db)
    db.flush()
    recommendation_service.refresh_for_student_course(db, attempt.student_id, attempt.assessment.course_id, result.id)
    return result


def grade_attempt(db: Session, attempt_id: int, submitted_answers: list[AnswerIn] | None) -> GradeOutcome:
    """Finalize an attempt exactly once and return its result. Safe to call repeatedly and concurrently."""
    from app.services.timer_service import is_expired

    attempt = lock_attempt(db, attempt_id)
    if attempt.status != AttemptStatus.IN_PROGRESS:
        db.commit()   # release the lock
        result = db.execute(select(Result).where(Result.attempt_id == attempt.id)).scalar_one()
        return GradeOutcome(result, already_finalized=True, late_answers_ignored=bool(submitted_answers))

    now = db_now(db)
    late = is_expired(attempt, now, grace=True)
    if submitted_answers and not late:
        upsert_answers(db, attempt, submitted_answers)
        db.flush()

    assessment = attempt.assessment
    computed = _compute(db, attempt, assessment)
    timed_out = late or (submitted_answers is None and is_expired(attempt, now))
    attempt.status = AttemptStatus.EXPIRED if timed_out else AttemptStatus.SUBMITTED
    attempt.submitted_at = min(now, attempt.expires_at) if attempt.status == AttemptStatus.EXPIRED else now
    result = Result(attempt_id=attempt.id, student_id=attempt.student_id, assessment_id=assessment.id,
                    graded_at=now, **computed)
    db.add(result)
    db.flush()
    recommendation_service.refresh_for_student_course(db, attempt.student_id, assessment.course_id, result.id)
    db.commit()
    db.refresh(result)
    return GradeOutcome(result, already_finalized=False, late_answers_ignored=bool(submitted_answers) and late)


def answers_released(assessment: Assessment, now) -> bool:
    from app.models import AnswerRelease
    if assessment.show_answers_after == AnswerRelease.IMMEDIATELY:
        return True
    if assessment.show_answers_after == AnswerRelease.AFTER_CLOSE:
        return assessment.available_until is not None and now >= assessment.available_until
    return False


def can_retake(db: Session, assessment: Assessment, student_id: int, now) -> bool:
    """True while the student could still start another attempt (attempts left and the window not closed)."""
    from app.models import AssessmentAttempt
    if assessment.available_until is not None and now >= assessment.available_until:
        return False
    used = db.scalar(select(func.count()).select_from(AssessmentAttempt).where(
        AssessmentAttempt.assessment_id == assessment.id, AssessmentAttempt.student_id == student_id))
    return used < assessment.max_attempts


def build_result_out(db: Session, result: Result, *, staff: bool, outcome: GradeOutcome | None = None):
    """Serialize a result. Answer key and explanations are included only for staff or once released."""
    from app.schemas.result import ResultOut, ReviewItem

    attempt = result.attempt
    assessment = result.assessment
    now = db_now(db)
    # The key is never shown while the student could retake the same questions.
    released = staff or (answers_released(assessment, now) and not can_retake(db, assessment, result.student_id, now))
    review = None
    if released:
        answers = {a.question_id: a for a in attempt.answers}
        review = []
        for link in assessment.question_links:
            q = link.question
            a = answers.get(q.id)
            review.append(ReviewItem(
                question_id=q.id, position=link.position, question_type=q.question_type.value, text=q.text,
                options=q.options, topic=q.topic, selected_option=a.selected_option if a else None,
                correct_option=q.correct_option, is_correct=bool(a and a.is_correct), explanation=q.explanation,
                text_answer=a.text_answer if a else None, accepted_answers=q.accepted_answers,
                model_answer=q.model_answer, language=q.language, awarded_marks=a.awarded_marks if a else None,
                max_marks=link.marks, review_status=a.review_status if a else None,
                feedback=a.feedback if a else ""))
    return ResultOut(
        attempt_id=attempt.id, assessment_id=assessment.id, assessment_title=assessment.title,
        fullscreen_exits=attempt.fullscreen_exits, auto_submitted_reason=attempt.auto_submitted_reason,
        course_id=assessment.course_id, course_title=assessment.course.title, status=attempt.status,
        started_at=attempt.started_at, submitted_at=attempt.submitted_at, total_questions=result.total_questions,
        correct_count=result.correct_count, incorrect_count=result.incorrect_count,
        unanswered_count=result.unanswered_count, score=result.score, max_score=result.max_score,
        percentage=float(result.percentage), passed=result.passed, is_final=result.is_final,
        pending_reviews=pending_reviews(db, attempt.id) if not result.is_final else 0,
        passing_percentage=float(assessment.passing_percentage), topic_breakdown=result.topic_breakdown,
        graded_at=result.graded_at, answers_released=released, review=review,
        already_finalized=outcome.already_finalized if outcome else False,
        late_answers_ignored=outcome.late_answers_ignored if outcome else False,
    )
