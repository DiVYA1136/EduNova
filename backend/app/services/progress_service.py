"""Learning progress per student and course.

completion_percentage = completed items / all items, where items are the course's lessons,
published assignments (counted when submitted) and published assessments (counted when submitted).
"""
from sqlalchemy import distinct, func, select
from sqlalchemy.orm import Session

from app.models import (
    Assessment, AssessmentAttempt, Course, CourseModule, Enrollment, Lesson, LessonProgress, User,
)
from app.schemas.content import CourseProgress, StudentProgressRow


def _pct(done: int, total: int) -> float:
    return round(100.0 * done / total, 1) if total else 0.0


def _assignment_counts(db: Session, student_id: int, course_id: int) -> tuple[int, int]:
    try:
        from app.models import Assignment, AssignmentSubmission
    except ImportError:  # pragma: no cover
        return 0, 0
    total = db.scalar(select(func.count()).select_from(Assignment)
                      .where(Assignment.course_id == course_id, Assignment.is_published)) or 0
    done = db.scalar(select(func.count()).select_from(AssignmentSubmission).join(Assignment)
                     .where(Assignment.course_id == course_id, Assignment.is_published,
                            AssignmentSubmission.student_id == student_id)) or 0
    return total, done


def course_progress(db: Session, student_id: int, course: Course) -> CourseProgress:
    lesson_rows = db.execute(select(Lesson.id, Lesson.module_id).join(CourseModule)
                             .where(CourseModule.course_id == course.id)).all()
    lesson_ids = [r[0] for r in lesson_rows]
    done_rows = db.execute(select(LessonProgress.lesson_id, LessonProgress.completed_at)
                           .where(LessonProgress.student_id == student_id, LessonProgress.lesson_id.in_(lesson_ids))
                           ).all() if lesson_ids else []
    done = {r[0] for r in done_rows}
    by_module: dict[int, list[int]] = {}
    for lid, mid in lesson_rows:
        by_module.setdefault(mid, []).append(lid)
    modules_total = db.scalar(select(func.count()).select_from(CourseModule).where(CourseModule.course_id == course.id))
    modules_done = sum(1 for ids in by_module.values() if ids and all(i in done for i in ids))

    a_total, a_done = _assignment_counts(db, student_id, course.id)
    q_total = db.scalar(select(func.count()).select_from(Assessment)
                        .where(Assessment.course_id == course.id, Assessment.is_published)) or 0
    q_done = db.scalar(select(func.count(distinct(AssessmentAttempt.assessment_id))).join(Assessment)
                       .where(Assessment.course_id == course.id, Assessment.is_published,
                              AssessmentAttempt.student_id == student_id,
                              AssessmentAttempt.submitted_at.is_not(None))) or 0
    total = len(lesson_ids) + a_total + q_total
    completed = len(done) + a_done + q_done
    last = max((r[1] for r in done_rows), default=None)
    return CourseProgress(course_id=course.id, course_code=course.code, course_title=course.title,
                          lessons_total=len(lesson_ids), lessons_completed=len(done),
                          modules_total=modules_total, modules_completed=modules_done,
                          assignments_total=a_total, assignments_submitted=a_done,
                          assessments_total=q_total, assessments_attempted=q_done,
                          completion_percentage=_pct(completed, total), last_activity=last)


def my_progress(db: Session, student: User) -> list[CourseProgress]:
    courses = db.scalars(select(Course).join(Enrollment, Enrollment.course_id == Course.id)
                         .where(Enrollment.student_id == student.id, Course.is_active).order_by(Course.title)).all()
    return [course_progress(db, student.id, c) for c in courses]


def course_students(db: Session, course: Course) -> list[StudentProgressRow]:
    students = db.execute(select(User.id, User.full_name, User.email).join(Enrollment, Enrollment.student_id == User.id)
                          .where(Enrollment.course_id == course.id).order_by(User.full_name)).all()
    rows = []
    for sid, name, email in students:
        p = course_progress(db, sid, course)
        rows.append(StudentProgressRow(student_id=sid, student_name=name, student_email=email,
                                       lessons_total=p.lessons_total, lessons_completed=p.lessons_completed,
                                       completion_percentage=p.completion_percentage))
    return rows
