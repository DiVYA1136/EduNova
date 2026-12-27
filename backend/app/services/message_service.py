"""Who may message whom.

Admin <-> anyone. Instructor <-> student who shares an active course with them (the student is enrolled
in a course the instructor teaches). Student <-> student enrolled in the same active course (classmates).
Every other pair is refused, including instructor <-> instructor.
"""
from sqlalchemy import and_, select
from sqlalchemy.orm import Session, aliased

from app.models import Course, Enrollment, Role, User


def _teaches(db: Session, instructor_id: int, student_id: int) -> bool:
    return db.scalar(select(Course.id).join(Enrollment, Enrollment.course_id == Course.id)
                     .where(Course.instructor_id == instructor_id, Course.is_active,
                            Enrollment.student_id == student_id).limit(1)) is not None


def _classmates(db: Session, a: int, b: int) -> bool:
    e1, e2 = aliased(Enrollment), aliased(Enrollment)
    return db.scalar(select(e1.id).join(e2, and_(e2.course_id == e1.course_id, e2.student_id == b))
                     .join(Course, Course.id == e1.course_id)
                     .where(e1.student_id == a, Course.is_active).limit(1)) is not None


def conversation_id_for(db: Session, a: int, b: int) -> int:
    """The one conversation of this pair, created on first use (safe under concurrent sends)."""
    from sqlalchemy import text
    one, two = min(a, b), max(a, b)
    db.execute(text("INSERT INTO conversations (participant_one_id, participant_two_id) VALUES (:a, :b) "
                    "ON CONFLICT ON CONSTRAINT uq_conversation_pair DO NOTHING"), {"a": one, "b": two})
    return db.execute(text("SELECT conversation_id FROM conversations WHERE participant_one_id = :a "
                           "AND participant_two_id = :b"), {"a": one, "b": two}).scalar_one()


def can_message(db: Session, a: User, b: User) -> bool:
    if a.id == b.id:
        return False
    roles = {a.role, b.role}
    if Role.ADMIN in roles:
        return True
    if roles == {Role.INSTRUCTOR, Role.STUDENT}:
        inst, stu = (a, b) if a.role == Role.INSTRUCTOR else (b, a)
        return _teaches(db, inst.id, stu.id)
    if roles == {Role.STUDENT}:
        return _classmates(db, a.id, b.id)
    return False


def contacts(db: Session, user: User) -> list[User]:
    active = select(User).where(User.is_active, User.id != user.id)
    if user.role == Role.ADMIN:
        q = active
    else:
        admins = select(User.id).where(User.role == Role.ADMIN)
        if user.role == Role.INSTRUCTOR:
            others = (select(Enrollment.student_id).join(Course, Course.id == Enrollment.course_id)
                      .where(Course.instructor_id == user.id, Course.is_active))
        else:
            my_courses = (select(Enrollment.course_id).join(Course, Course.id == Enrollment.course_id)
                          .where(Enrollment.student_id == user.id, Course.is_active))
            others = (select(Course.instructor_id).where(Course.id.in_(my_courses), Course.instructor_id.is_not(None))
                      .union(select(Enrollment.student_id).where(Enrollment.course_id.in_(my_courses))))
        q = active.where(User.id.in_(admins.union(others)))
    return list(db.scalars(q.order_by(User.role, User.full_name)))
