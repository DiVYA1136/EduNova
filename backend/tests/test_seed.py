"""The demo seed (database/seed_data.py) against the real test database."""
import importlib.util
import os

from sqlalchemy import func, select

from app.models import (
    Assessment, AssessmentAttempt, Course, Enrollment, Material, Question, Recommendation, Result, Role, User,
)
from app.utils.security import hash_password, verify_password

_PATH = os.path.join(os.path.dirname(__file__), "..", "..", "database", "seed_data.py")


def _seed_module():
    spec = importlib.util.spec_from_file_location("seed_data", _PATH)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _counts(db):
    return {m.__name__: db.scalar(select(func.count()).select_from(m)) for m in
            (User, Course, Enrollment, Material, Question, Assessment, AssessmentAttempt, Result, Recommendation)}


def test_seed_creates_complete_demo_and_is_idempotent(db):
    seed = _seed_module()
    seed.run(db)
    users = db.scalars(select(User)).all()
    by_email = {u.email: u for u in users}
    # the three documented development accounts, with hashed passwords
    for email, role, pw in [("admin@learntrack.local", Role.ADMIN, "Admin@12345"),
                            ("instructor@learntrack.local", Role.INSTRUCTOR, "Instructor@12345"),
                            ("student@learntrack.local", Role.STUDENT, "Student@12345")]:
        u = by_email[email]
        assert u.role == role and u.is_active
        assert u.hashed_password != pw and verify_password(pw, u.hashed_password)
    assert sum(u.role == Role.INSTRUCTOR for u in users) >= 3
    assert sum(u.role == Role.STUDENT for u in users) >= 10
    courses = db.scalars(select(Course)).all()
    assert len(courses) >= 5 and all(c.category and c.description and c.instructor_id for c in courses)
    first = _counts(db)
    assert first["Material"] >= 5 and first["Assessment"] >= 5 and first["Result"] >= 10
    assert first["Recommendation"] >= 1
    # instructors have drafts waiting in their review queue, plus a rejected example
    statuses = [q.status.value for q in db.scalars(select(Question))]
    assert statuses.count("DRAFT") >= 6 and statuses.count("REJECTED") >= 1
    # the primary student has history, a recommendation, and at least one assessment still to take
    student = by_email["student@learntrack.local"]
    assert db.scalar(select(func.count()).select_from(Result).join(AssessmentAttempt)
                     .where(AssessmentAttempt.student_id == student.id)) >= 2
    assert db.scalar(select(func.count()).select_from(Recommendation)
                     .where(Recommendation.student_id == student.id, Recommendation.is_active)) >= 1

    seed.run(db)  # second run: nothing new, nothing duplicated
    assert _counts(db) == first


def test_seed_never_overwrites_an_existing_account(db, make_user):
    existing = make_user(Role.STUDENT, email="student@learntrack.local", password="MyOwnPass99", full_name="Real Me")
    seed = _seed_module()
    seed.run(db)
    db.refresh(existing)
    assert existing.full_name == "Real Me"
    assert verify_password("MyOwnPass99", existing.hashed_password)
    assert not verify_password("Student@12345", existing.hashed_password)
    assert hash_password  # imported helper used by fixtures


def test_seed_refuses_mismatched_role_without_writing(db, make_user):
    make_user(Role.STUDENT, email="instructor@learntrack.local")
    seed = _seed_module()
    try:
        seed.run(db)
        raised = False
    except SystemExit as e:
        raised = "instructor@learntrack.local" in str(e)
    assert raised
    db.rollback()
    assert db.scalar(select(func.count()).select_from(Course)) == 0
