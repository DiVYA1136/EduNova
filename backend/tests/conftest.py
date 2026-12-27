"""Test fixtures. Tests run against a real PostgreSQL database (a dedicated *_test database, e.g. learntrack_test) so constraints,
row locks and timestamps behave exactly as in production. Tables are truncated after each test."""
import os

from dotenv import dotenv_values

_env = dotenv_values(os.path.join(os.path.dirname(__file__), "..", ".env"))
TEST_DB = os.environ.get("TEST_DATABASE_URL") or _env.get("TEST_DATABASE_URL") or \
    "postgresql+psycopg://postgres:postgres@localhost:5432/learntrack_test"
for _prefix in ("postgresql://", "postgres://"):  # same normalisation as app.config (psycopg3 driver)
    if TEST_DB.startswith(_prefix):
        TEST_DB = "postgresql+psycopg://" + TEST_DB[len(_prefix):]
# Every test truncates all tables: refuse to run against anything that is not a dedicated *_test database.
if not TEST_DB.split("?")[0].rsplit("/", 1)[-1].endswith("_test"):
    raise RuntimeError(f"TEST_DATABASE_URL must name a database ending in _test, got {TEST_DB.rsplit('/', 1)[-1]!r}")
os.environ["DATABASE_URL"] = TEST_DB
os.environ["OPENAI_API_KEY"] = ""          # never call the real AI from tests
os.environ["UPLOAD_DIR"] = os.path.join(os.path.dirname(__file__), ".uploads")
os.environ["STORAGE_BACKEND"] = "local"

import pytest  # noqa: E402
from alembic import command  # noqa: E402
from alembic.config import Config  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import text  # noqa: E402

import app.models  # noqa: E402,F401
from app.database import Base, SessionLocal, engine  # noqa: E402

# Reference data seeded by migrations (roles, permissions) is kept; everything else is emptied. Schema-qualified so
# the role schemas' profile tables are included.
_KEEP = {"roles", "permissions", "role_permissions"}
TABLES = ", ".join(t.fullname for t in reversed(Base.metadata.sorted_tables) if t.name not in _KEEP)


@pytest.fixture(scope="session", autouse=True)
def _migrate():
    cfg = Config(os.path.join(os.path.dirname(__file__), "..", "alembic.ini"))
    cfg.set_main_option("script_location", os.path.join(os.path.dirname(__file__), "..", "alembic"))
    os.environ["ALEMBIC_DATABASE_URL"] = TEST_DB
    command.upgrade(cfg, "head")
    yield
    import shutil
    shutil.rmtree(os.environ["UPLOAD_DIR"], ignore_errors=True)   # files written by upload tests


@pytest.fixture(autouse=True)
def _clean_db():
    from app.utils.rate_limit import limiter
    limiter.reset()
    # Also truncate first, so rows left by an interrupted earlier run cannot break the next test.
    with engine.begin() as conn:
        conn.execute(text(f"TRUNCATE {TABLES} RESTART IDENTITY CASCADE"))
    yield
    with engine.begin() as conn:
        conn.execute(text(f"TRUNCATE {TABLES} RESTART IDENTITY CASCADE"))


@pytest.fixture
def db():
    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()


@pytest.fixture
def client():
    from app.main import app
    return TestClient(app)


@pytest.fixture
def make_user(db):
    from app.models import Role, User
    from app.utils.security import hash_password

    counter = {"n": 0}

    def _make(role: Role = Role.STUDENT, password: str = "Password123!", **kw) -> User:
        counter["n"] += 1
        user = User(
            email=kw.pop("email", f"{role.value.lower()}{counter['n']}@example.com"),
            full_name=kw.pop("full_name", f"{role.value.title()} {counter['n']}"),
            hashed_password=hash_password(password),
            role=role,
            **kw,
        )
        db.add(user)
        db.commit()
        return user

    return _make


@pytest.fixture
def auth_header():
    from app.utils.security import create_access_token

    def _hdr(user) -> dict:
        return {"Authorization": f"Bearer {create_access_token(user.id, user.role.value)}"}

    return _hdr


@pytest.fixture
def make_course(db):
    from app.models import Course

    counter = {"n": 0}

    def _make(instructor=None, **kw) -> Course:
        counter["n"] += 1
        course = Course(code=kw.pop("code", f"C{counter['n']:03d}"), title=kw.pop("title", f"Course {counter['n']}"),
                        description=kw.pop("description", ""), instructor_id=instructor.id if instructor else None, **kw)
        db.add(course)
        db.commit()
        return course

    return _make


@pytest.fixture
def enroll(db):
    from app.models import Enrollment

    def _enroll(student, course):
        db.add(Enrollment(student_id=student.id, course_id=course.id))
        db.commit()

    return _enroll


@pytest.fixture
def make_question(db):
    from app.models import Difficulty, Question, QuestionSource, QuestionStatus

    counter = {"n": 0}

    def _make(course, creator=None, status=QuestionStatus.APPROVED, topic="General", correct=0, **kw) -> Question:
        counter["n"] += 1
        q = Question(course_id=course.id, created_by=creator.id if creator else None,
                     text=kw.pop("text", f"Question number {counter['n']}?"),
                     options=kw.pop("options", ["Alpha", "Beta", "Gamma", "Delta"]), correct_option=correct,
                     explanation=kw.pop("explanation", "Because."), topic=topic,
                     difficulty=kw.pop("difficulty", Difficulty.EASY), status=status,
                     source=kw.pop("source", QuestionSource.MANUAL), **kw)
        db.add(q)
        db.commit()
        return q

    return _make


@pytest.fixture
def make_assessment(db):
    from app.models import AnswerRelease, Assessment, AssessmentQuestion

    def _make(course, questions, published=True, **kw) -> Assessment:
        a = Assessment(course_id=course.id, title=kw.pop("title", "Quiz"), description="",
                       duration_minutes=kw.pop("duration_minutes", 30),
                       passing_percentage=kw.pop("passing_percentage", 50),
                       is_published=published, show_answers_after=kw.pop("show_answers_after", AnswerRelease.IMMEDIATELY),
                       **kw)
        db.add(a)
        db.flush()
        for i, q in enumerate(questions):
            db.add(AssessmentQuestion(assessment_id=a.id, question_id=q.id, position=i + 1, marks=q.marks))
        db.commit()
        return a

    return _make


@pytest.fixture
def quiz_setup(make_user, make_course, enroll, make_question, make_assessment):
    """Instructor, enrolled student, course, 4 approved questions (2 OOP, 2 SQL; correct option = 0)
    and a published 30-minute assessment."""
    from types import SimpleNamespace

    inst = make_user(Role_INSTRUCTOR())
    student = make_user(Role_STUDENT())
    course = make_course(inst, title="Java Programming")
    enroll(student, course)
    qs = [make_question(course, inst, topic="OOP"), make_question(course, inst, topic="OOP"),
          make_question(course, inst, topic="SQL"), make_question(course, inst, topic="SQL")]
    assessment = make_assessment(course, qs)
    return SimpleNamespace(inst=inst, student=student, course=course, questions=qs, assessment=assessment)


def Role_INSTRUCTOR():
    from app.models import Role
    return Role.INSTRUCTOR


def Role_STUDENT():
    from app.models import Role
    return Role.STUDENT


def expire_attempt(db, attempt_id: int, seconds_ago: int = 60) -> None:
    # Simulates time passing: the attempt started earlier and its deadline is now in the past (started_at moves
    # back too, so the attempt still satisfies ck_attempts_expiry_after_start like a real expired attempt).
    db.execute(text("UPDATE assessment_attempts SET started_at = now() - make_interval(secs => :s + 3600), "
                    "expires_at = now() - make_interval(secs => :s) WHERE id = :id"),
               {"s": seconds_ago, "id": attempt_id})
    db.commit()


@pytest.fixture
def open_registration(monkeypatch):
    """Public student sign-up is off by default; tests of the sign-up flow switch it on."""
    from app.config import settings
    monkeypatch.setattr(settings, "ALLOW_STUDENT_REGISTRATION", True)


def _gate_for(s, u) -> str | None:
    """Issue a code for an admin/instructor and verify it, returning the single-use sign-in pass."""
    import secrets
    from app.models import Role
    from app.services import access_code_service
    from app.utils.security import create_gate_token
    if u is None or u.role not in (Role.ADMIN, Role.INSTRUCTOR):
        return None
    row, _, _ = access_code_service.issue(s, u, None, replace=True)
    row.gate_nonce = secrets.token_hex(16)
    s.commit()
    return create_gate_token(u.id, u.role.value, row.id, row.gate_nonce)


@pytest.fixture
def instructor_gate(db):
    """Sign-in pass for an admin's or instructor's password step (as if their access code had been verified)."""
    def _gate(user) -> str:
        from app.database import SessionLocal
        from app.models import User
        with SessionLocal() as s:
            return _gate_for(s, s.get(User, user.id))
    return _gate


def gate_for_email(email: str) -> str | None:
    """Sign-in pass for the admin or instructor with this email (None for students): stands in for the
    access-code step in tests that are about the password step."""
    from app.database import SessionLocal
    from app.models import User
    with SessionLocal() as s:
        return _gate_for(s, s.query(User).filter(User.email.ilike(email)).first())
