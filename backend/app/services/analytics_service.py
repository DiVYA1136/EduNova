"""Analytics computed with SQL aggregation over real records. No hardcoded numbers."""
from decimal import Decimal

from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.models import Assessment, AssessmentAttempt, AttemptStatus, Course, Result, Role, User
from app.utils.helpers import round2


def admin_overview(db: Session) -> dict:
    def count(q):
        return db.execute(q).scalar_one()

    total_students = count(select(func.count(User.id)).where(User.role == Role.STUDENT, User.is_active))
    total_instructors = count(select(func.count(User.id)).where(User.role == Role.INSTRUCTOR, User.is_active))
    total_courses = count(select(func.count(Course.id)).where(Course.is_active))
    total_assessments = count(select(func.count(Assessment.id)))
    published_assessments = count(select(func.count(Assessment.id)).where(Assessment.is_published))
    completed = count(select(func.count(AssessmentAttempt.id)).where(
        AssessmentAttempt.status.in_([AttemptStatus.SUBMITTED, AttemptStatus.EXPIRED])))
    agg = db.execute(select(func.avg(Result.percentage), func.count(Result.id),
                            func.count(Result.id).filter(Result.passed))).one()
    avg_score, n_results, n_passed = agg
    return {
        "total_students": total_students,
        "total_instructors": total_instructors,
        "total_courses": total_courses,
        "total_assessments": total_assessments,
        "published_assessments": published_assessments,
        "completed_attempts": completed,
        "average_score": round2(avg_score),
        "pass_rate": round2(100 * n_passed / n_results) if n_results else 0.0,
    }


FINAL_STATUSES = (AttemptStatus.SUBMITTED, AttemptStatus.EXPIRED)


def topic_performance(db: Session, *, student_id: int | None = None, course_id: int | None = None,
                      assessment_id: int | None = None, latest_only: bool = False,
                      course_ids: list[int] | None = None) -> list[dict]:
    """Per-topic results aggregated from marked answers: percentage is the share of the topic's marks earned
    (the same as the share of correct answers when every question is worth one mark). Answers still waiting for
    the instructor's marks are left out until they are marked.

    latest_only: use only each student's most recent graded attempt per assessment (current standing).
    """
    from sqlalchemy import case

    from app.models import Answer, AssessmentQuestion, Question

    q = (select(Question.topic,
                func.count(case((Answer.awarded_marks >= AssessmentQuestion.marks, 1))).label("correct"),
                func.count(Answer.id).label("total"),
                func.coalesce(func.sum(func.least(Answer.awarded_marks, AssessmentQuestion.marks)), 0).label("earned"),
                func.coalesce(func.sum(AssessmentQuestion.marks), 0).label("possible"))
         .join(Answer, Answer.question_id == Question.id)
         .join(AssessmentAttempt, AssessmentAttempt.id == Answer.attempt_id)
         .join(Assessment, Assessment.id == AssessmentAttempt.assessment_id)
         .join(AssessmentQuestion, (AssessmentQuestion.assessment_id == Assessment.id)
               & (AssessmentQuestion.question_id == Question.id))
         .where(AssessmentAttempt.status.in_(FINAL_STATUSES), Answer.awarded_marks.is_not(None)))
    if student_id is not None:
        q = q.where(AssessmentAttempt.student_id == student_id)
    if course_id is not None:
        q = q.where(Assessment.course_id == course_id)
    if assessment_id is not None:
        q = q.where(Assessment.id == assessment_id)
    if course_ids is not None:
        q = q.where(Assessment.course_id.in_(course_ids or [-1]))
    if latest_only:
        latest = (select(AssessmentAttempt.id)
                  .where(AssessmentAttempt.status.in_(FINAL_STATUSES))
                  .distinct(AssessmentAttempt.student_id, AssessmentAttempt.assessment_id)
                  .order_by(AssessmentAttempt.student_id, AssessmentAttempt.assessment_id,
                            AssessmentAttempt.submitted_at.desc(), AssessmentAttempt.id.desc()))
        q = q.where(AssessmentAttempt.id.in_(latest))
    rows = db.execute(q.group_by(Question.topic).order_by(Question.topic)).all()
    return [{"topic": t, "correct": c, "total": n, "marks": int(e), "max_marks": int(p),
             "percentage": round2(100 * e / p) if p else 0.0} for t, c, n, e, p in rows]


def _result_stats(db: Session, *conds) -> tuple[float, float, int]:
    q = select(func.avg(Result.percentage), func.count(Result.id), func.count(Result.id).filter(Result.passed)) \
        .join(Assessment, Assessment.id == Result.assessment_id)
    for c in conds:
        q = q.where(c)
    avg, n, passed = db.execute(q).one()
    return round2(avg), (round2(100 * passed / n) if n else 0.0), n


def course_performance(db: Session, course_ids: list[int] | None = None) -> list[dict]:
    from app.models import Enrollment

    q = select(Course).where(Course.is_active).order_by(Course.code)
    if course_ids is not None:
        q = q.where(Course.id.in_(course_ids or [-1]))
    out = []
    for c in db.execute(q).scalars():
        avg, pass_rate, n = _result_stats(db, Assessment.course_id == c.id)
        students = db.execute(select(func.count(Enrollment.id)).where(Enrollment.course_id == c.id)).scalar_one()
        assessments = db.execute(select(func.count(Assessment.id)).where(Assessment.course_id == c.id)).scalar_one()
        out.append({"course_id": c.id, "course_code": c.code, "course_title": c.title,
                    "instructor": c.instructor.full_name if c.instructor else None, "students": students,
                    "assessments": assessments, "attempts": n, "average_score": avg, "pass_rate": pass_rate})
    return out


def score_distribution(db: Session, *conds) -> list[dict]:
    from sqlalchemy import case

    bucket = case((Result.percentage < 40, "0-39"), (Result.percentage < 50, "40-49"),
                  (Result.percentage < 60, "50-59"), (Result.percentage < 75, "60-74"), else_="75-100")
    q = select(bucket, func.count(Result.id)).join(Assessment, Assessment.id == Result.assessment_id)
    for c in conds:
        q = q.where(c)
    counts = dict(db.execute(q.group_by(bucket)).all())
    return [{"range": r, "count": counts.get(r, 0)} for r in ("0-39", "40-49", "50-59", "60-74", "75-100")]


def _view_row(db: Session, sql: str, **params) -> dict:
    """One row of a role view (admin.dashboard_summary, …) as plain JSON-friendly values."""
    row = db.execute(text(sql), params).mappings().first()
    return {k: (float(v) if isinstance(v, Decimal) else v) for k, v in (row or {}).items()}


def admin_summary(db: Session) -> dict:
    return _view_row(db, "SELECT * FROM admin.dashboard_summary")


def recent_activities(db: Session, limit: int = 10) -> list[dict]:
    rows = db.execute(text("SELECT * FROM admin.recent_activities LIMIT :n"), {"n": limit}).mappings().all()
    return [dict(r) for r in rows]


def admin_dashboard(db: Session) -> dict:
    return {"overview": admin_overview(db), "course_performance": course_performance(db),
            "topic_performance": topic_performance(db), "score_distribution": score_distribution(db),
            "recent_results": recent_results(db), "summary": admin_summary(db),
            "recent_activities": recent_activities(db)}


def recent_results(db: Session, course_ids: list[int] | None = None, limit: int = 10) -> list[dict]:
    q = (select(Result, User.full_name, Assessment.title, Course.title)
         .join(User, User.id == Result.student_id).join(Assessment, Assessment.id == Result.assessment_id)
         .join(Course, Course.id == Assessment.course_id).order_by(Result.graded_at.desc()).limit(limit))
    if course_ids is not None:
        q = q.where(Assessment.course_id.in_(course_ids or [-1]))
    return [{"attempt_id": r.attempt_id, "student_name": name, "assessment_title": at, "course_title": ct,
             "percentage": float(r.percentage), "passed": r.passed, "graded_at": r.graded_at}
            for r, name, at, ct in db.execute(q).all()]


def student_performance(db: Session, course_ids: list[int]) -> list[dict]:
    """One row per student enrolled in any of the given courses."""
    from app.models import Enrollment

    if not course_ids:
        return []
    rows = db.execute(
        select(User.id, User.full_name, User.email,
               func.count(Result.id), func.avg(Result.percentage), func.count(Result.id).filter(Result.passed),
               func.max(Result.graded_at))
        .join(Enrollment, Enrollment.student_id == User.id)
        .outerjoin(Result, (Result.student_id == User.id) & Result.assessment_id.in_(
            select(Assessment.id).where(Assessment.course_id.in_(course_ids))))
        .where(Enrollment.course_id.in_(course_ids))
        .group_by(User.id).order_by(User.full_name)).all()
    out = []
    for sid, name, email, n, avg, passed, last in rows:
        topics = topic_performance(db, student_id=sid, latest_only=True, course_ids=course_ids) if n else []
        out.append({"student_id": sid, "student_name": name, "email": email, "attempts": n,
                    "average_score": round2(avg), "passed": passed, "last_attempt": last,
                    "weak_topics": [t["topic"] for t in topics if t["percentage"] < 50],
                    "strong_topics": [t["topic"] for t in topics if t["percentage"] >= 75]})
    return out


def assessment_performance(db: Session, course_ids: list[int]) -> list[dict]:
    if not course_ids:
        return []
    out = []
    for a in db.execute(select(Assessment).where(Assessment.course_id.in_(course_ids))
                        .order_by(Assessment.created_at.desc())).scalars():
        avg, pass_rate, n = _result_stats(db, Result.assessment_id == a.id)
        out.append({"assessment_id": a.id, "title": a.title, "course_title": a.course.title,
                    "is_published": a.is_published, "attempts": n, "average_score": avg, "pass_rate": pass_rate})
    return out


def difficulty_performance(db: Session, course_ids: list[int]) -> list[dict]:
    """Share of marks earned per question difficulty (only marked answers count)."""
    from app.models import Answer, AssessmentQuestion, Question

    if not course_ids:
        return []
    rows = db.execute(
        select(Question.difficulty, func.count(Answer.id), func.sum(Answer.awarded_marks),
               func.sum(AssessmentQuestion.marks))
        .select_from(Answer)
        .join(AssessmentAttempt, AssessmentAttempt.id == Answer.attempt_id)
        .join(Result, Result.attempt_id == AssessmentAttempt.id)
        .join(Question, Question.id == Answer.question_id)
        .join(AssessmentQuestion, (AssessmentQuestion.assessment_id == AssessmentAttempt.assessment_id)
              & (AssessmentQuestion.question_id == Answer.question_id))
        .where(Question.course_id.in_(course_ids), Answer.awarded_marks.is_not(None))
        .group_by(Question.difficulty)).all()
    order = {"EASY": 0, "MEDIUM": 1, "HARD": 2}
    out = [{"difficulty": d.value, "answers": n, "marks": int(e or 0), "max_marks": int(p or 0),
            "percentage": round2(100 * (e or 0) / p) if p else 0.0} for d, n, e, p in rows]
    return sorted(out, key=lambda r: order.get(r["difficulty"], 9))


def assessment_detail(db: Session, a: Assessment) -> dict:
    """Average, pass rate, attempts and the share of correct answers for each question of one assessment."""
    from app.models import Answer, AssessmentQuestion, Question

    avg, pass_rate, n = _result_stats(db, Result.assessment_id == a.id)
    stats = {qid: (cnt, ok) for qid, cnt, ok in db.execute(
        select(Answer.question_id, func.count(Answer.id), func.count(Answer.id).filter(Answer.is_correct))
        .join(AssessmentAttempt, AssessmentAttempt.id == Answer.attempt_id)
        .join(Result, Result.attempt_id == AssessmentAttempt.id)
        .where(AssessmentAttempt.assessment_id == a.id, Answer.is_correct.is_not(None))
        .group_by(Answer.question_id))}
    questions = []
    for link, q in db.execute(select(AssessmentQuestion, Question).join(Question, Question.id == AssessmentQuestion.question_id)
                              .where(AssessmentQuestion.assessment_id == a.id).order_by(AssessmentQuestion.position)):
        cnt, ok = stats.get(q.id, (0, 0))
        questions.append({"question_id": q.id, "position": link.position, "text": q.text, "topic": q.topic,
                          "question_type": q.question_type, "difficulty": q.difficulty.value, "marks": link.marks,
                          "answers": cnt, "correct_rate": round2(100 * ok / cnt) if cnt else None})
    return {"assessment_id": a.id, "title": a.title, "course_title": a.course.title, "attempts": n,
            "average_score": avg, "pass_rate": pass_rate, "questions": questions}


def instructor_dashboard(db: Session, instructor_id: int, course_id: int | None = None) -> dict:
    from app.models import Enrollment, Question, QuestionStatus

    ids = list(db.execute(select(Course.id).where(Course.instructor_id == instructor_id, Course.is_active)).scalars())
    scope = [course_id] if course_id in ids else ids
    avg, pass_rate, n = _result_stats(db, Assessment.course_id.in_(scope or [-1]))
    students = db.execute(select(func.count(func.distinct(Enrollment.student_id)))
                          .where(Enrollment.course_id.in_(scope or [-1]))).scalar_one()
    question_count = db.execute(select(func.count(Question.id)).where(
        Question.course_id.in_(scope or [-1]), Question.status != QuestionStatus.REJECTED)).scalar_one()
    assessments = db.execute(select(func.count(Assessment.id)).where(Assessment.course_id.in_(scope or [-1]))).scalar_one()
    topics: list[dict] = []
    for cid in scope:
        topics += [t | {"course_id": cid} for t in topic_performance(db, course_id=cid)]
    return {
        "overview": {"total_courses": len(scope), "total_students": students, "total_assessments": assessments,
                     "question_count": question_count, "completed_attempts": n, "average_score": avg,
                     "pass_rate": pass_rate},
        "course_performance": course_performance(db, scope),
        "topic_performance": topics,
        "student_performance": student_performance(db, scope),
        "assessment_performance": assessment_performance(db, scope),
        "difficulty_performance": difficulty_performance(db, scope),
        "score_distribution": score_distribution(db, Assessment.course_id.in_(scope or [-1])),
        "recent_results": recent_results(db, scope),
        "summary": _view_row(db, "SELECT * FROM instructor.dashboard_summary WHERE instructor_id = :i", i=instructor_id),
    }


def student_dashboard(db: Session, student_id: int) -> dict:
    from app.models import Enrollment, Recommendation

    enrolled = list(db.execute(select(Course).join(Enrollment, Enrollment.course_id == Course.id)
                               .where(Enrollment.student_id == student_id, Course.is_active)
                               .order_by(Course.code)).scalars())
    avg, pass_rate, n = _result_stats(db, Result.student_id == student_id)
    passed = db.execute(select(func.count(Result.id)).where(Result.student_id == student_id, Result.passed)).scalar_one()
    active_recs = db.execute(select(func.count(Recommendation.id)).where(
        Recommendation.student_id == student_id, Recommendation.is_active)).scalar_one()
    available = db.execute(select(func.count(Assessment.id)).where(
        Assessment.is_published, Assessment.course_id.in_([c.id for c in enrolled] or [-1]))).scalar_one()
    trend = db.execute(select(Result.graded_at, Result.percentage, Assessment.title, Result.attempt_id)
                       .join(Assessment, Assessment.id == Result.assessment_id)
                       .where(Result.student_id == student_id).order_by(Result.graded_at)).all()
    courses = []
    for c in enrolled:
        c_avg, c_pass, c_n = _result_stats(db, Result.student_id == student_id, Assessment.course_id == c.id)
        courses.append({"course_id": c.id, "course_title": c.title, "attempts": c_n, "average_score": c_avg,
                        "pass_rate": c_pass})
    return {
        "overview": {"enrolled_courses": len(enrolled), "available_assessments": available,
                     "completed_assessments": n, "average_score": avg, "passed": passed, "pass_rate": pass_rate,
                     "active_recommendations": active_recs},
        "score_trend": [{"graded_at": g, "percentage": float(p), "assessment_title": t, "attempt_id": a}
                        for g, p, t, a in trend],
        "topic_performance": topic_performance(db, student_id=student_id),
        "course_performance": courses,
        "summary": _view_row(db, "SELECT * FROM student.dashboard_summary WHERE student_id = :s", s=student_id),
    }
