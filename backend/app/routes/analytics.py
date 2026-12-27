from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import ensure_instructor_owns_course, require_admin, require_instructor, require_student
from app.models import Assessment, AssessmentAttempt, Course, Enrollment, Recommendation, Result, User
from app.schemas.user import UserOut
from app.services import analytics_service

router = APIRouter(prefix="/api/analytics", tags=["analytics"])


@router.get("/admin")
def admin_analytics(_: User = Depends(require_admin), db: Session = Depends(get_db)):
    return analytics_service.admin_dashboard(db)


@router.get("/instructor")
def instructor_analytics(course_id: int | None = None, user: User = Depends(require_instructor),
                         db: Session = Depends(get_db)):
    if course_id is not None:
        ensure_instructor_owns_course(db, course_id, user)
    return analytics_service.instructor_dashboard(db, user.id, course_id)


@router.get("/instructor/students/{student_id}")
def instructor_student_detail(student_id: int, user: User = Depends(require_instructor),
                              db: Session = Depends(get_db)):
    course_ids = list(db.execute(select(Course.id).join(Enrollment, Enrollment.course_id == Course.id).where(
        Course.instructor_id == user.id, Enrollment.student_id == student_id)).scalars())
    student = db.get(User, student_id)
    if not course_ids or student is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Student not found in your courses")
    results = db.execute(select(Result, Assessment.title, AssessmentAttempt.status)
                         .join(Assessment, Assessment.id == Result.assessment_id)
                         .join(AssessmentAttempt, AssessmentAttempt.id == Result.attempt_id)
                         .where(Result.student_id == student_id, Assessment.course_id.in_(course_ids))
                         .order_by(Result.graded_at.desc())).all()
    topics = []
    for cid in course_ids:
        topics += analytics_service.topic_performance(db, student_id=student_id, course_id=cid)
    recs = db.scalars(select(Recommendation).where(Recommendation.student_id == student_id,
                                                   Recommendation.course_id.in_(course_ids),
                                                   Recommendation.is_active)
                      .order_by(Recommendation.score_percentage, Recommendation.id)).all()
    return {
        "student": UserOut.model_validate(student),
        "results": [{"attempt_id": r.attempt_id, "assessment_title": t, "status": st, "percentage": float(r.percentage),
                     "passed": r.passed, "graded_at": r.graded_at} for r, t, st in results],
        "topic_performance": topics,
        "weak_topics": [t["topic"] for t in topics if t["percentage"] < 50],
        "strong_topics": [t["topic"] for t in topics if t["percentage"] >= 75],
        "recommendations": [{"id": r.id, "course_id": r.course_id, "topic": r.topic,
                             "score_percentage": float(r.score_percentage), "message": r.message,
                             "study_points": r.study_points} for r in recs],
    }


@router.get("/instructor/assessments/{assessment_id}")
def instructor_assessment_detail(assessment_id: int, user: User = Depends(require_instructor),
                                 db: Session = Depends(get_db)):
    a = db.get(Assessment, assessment_id)
    if a is None or a.course.instructor_id != user.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Assessment not found in your courses")
    return analytics_service.assessment_detail(db, a)


@router.get("/student")
def student_analytics(user: User = Depends(require_student), db: Session = Depends(get_db)):
    return analytics_service.student_dashboard(db, user.id)
