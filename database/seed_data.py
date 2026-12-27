"""Load fictional DEVELOPMENT-ONLY demo data into the LearnTrack PostgreSQL database.

Usage (from the repository root, after `alembic upgrade head`):
    backend/.venv/Scripts/python database/seed_data.py            # Windows
    backend/.venv/bin/python database/seed_data.py                # macOS/Linux

Idempotent: every record is looked up by its natural key (user email, course code, question text,
assessment title, ...) and only created when missing. Existing users and their passwords are never
changed, so the script is safe to re-run at any time and never deletes anything.

    --reset --yes   DEVELOPMENT ONLY and DESTRUCTIVE: truncates every table first.

All grading goes through the real grading service, so results, topic scores and recommendations are
exactly what the application itself would produce. The accounts below are demo accounts for local
development: never create them in a production database.
"""
import argparse
import os
import random
import sys
from datetime import timedelta

BACKEND = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "backend")
sys.path.insert(0, BACKEND)
os.chdir(BACKEND)  # so backend/.env and the relative upload directory resolve

from sqlalchemy import func, select, text  # noqa: E402

import app.models  # noqa: E402,F401
from app.config import settings  # noqa: E402
from app.services import user_service  # noqa: E402
from app.database import Base, SessionLocal, engine  # noqa: E402
from app.models import (  # noqa: E402
    AnswerRelease, Assessment, AssessmentAttempt, AssessmentQuestion, Course, Difficulty, Enrollment, Material,
    Question, QuestionSource, QuestionStatus, Result, Role, User,
)
from app.schemas.assessment import AnswerIn  # noqa: E402
from app.services import grading_service, timer_service  # noqa: E402
from app.services.material_service import get_storage  # noqa: E402
from app.services.question_bank import BANK  # noqa: E402
from app.utils.helpers import db_now  # noqa: E402
from app.utils.security import hash_password  # noqa: E402

DOMAIN = "learntrack.local"
PASSWORDS = {Role.ADMIN: "Admin@12345", Role.INSTRUCTOR: "Instructor@12345", Role.STUDENT: "Student@12345"}

ADMINS = [("Ada Admin", "admin")]
# key, full name, email local part. Key "priya" owns the primary instructor login.
INSTRUCTORS = [("priya", "Dr. Priya Raman", "instructor"), ("marcus", "Prof. Marcus Lee", "marcus.lee"),
               ("elena", "Dr. Elena Garcia", "elena.garcia")]
STUDENTS = [("rahul", "Rahul Verma", "student"), ("ananya", "Ananya Iyer", "ananya.iyer"),
            ("kevin", "Kevin Okafor", "kevin.okafor"), ("sofia", "Sofia Martins", "sofia.martins"),
            ("liam", "Liam Chen", "liam.chen"), ("meera", "Meera Nair", "meera.nair"),
            ("arjun", "Arjun Mehta", "arjun.mehta"), ("chloe", "Chloe Dubois", "chloe.dubois"),
            ("daniel", "Daniel Kim", "daniel.kim"), ("fatima", "Fatima Hassan", "fatima.hassan"),
            ("noah", "Noah Williams", "noah.williams")]

# code, title, category, description, instructor key
COURSES = [
    ("JAVA101", "Java Programming", "Programming",
     "Core Java: syntax, object-oriented programming, exceptions and the JVM.", "priya"),
    ("DBS201", "Database Systems", "Data Management",
     "Relational modelling, SQL querying, normalization and transactions.", "marcus"),
    ("DSA150", "Data Structures & Algorithms", "Computer Science",
     "Arrays, stacks, queues, trees, sorting, searching and complexity analysis.", "priya"),
    ("PY110", "Python Fundamentals", "Programming",
     "Python types, control flow, functions, comprehensions and generators.", "marcus"),
    ("WEB120", "Web Development Basics", "Web Development",
     "HTTP, HTML and CSS layout, JavaScript essentials and an introduction to React.", "elena"),
]
ENROLL = {
    "rahul": ["JAVA101", "DBS201", "DSA150", "WEB120"], "ananya": ["JAVA101", "DBS201", "PY110"],
    "kevin": ["JAVA101", "DSA150", "WEB120"], "sofia": ["DBS201", "DSA150", "PY110"],
    "liam": ["JAVA101", "DBS201", "DSA150"], "meera": ["JAVA101", "PY110", "WEB120"],
    "arjun": ["PY110", "WEB120", "DSA150"], "chloe": ["WEB120", "DBS201"], "daniel": ["JAVA101", "PY110"],
    "fatima": ["DBS201", "DSA150", "WEB120"], "noah": ["PY110", "WEB120"],
}

MATERIALS = {
    "JAVA101": [("Object-Oriented Programming Notes", "OOP", "Classes, inheritance, polymorphism, encapsulation."),
                ("Java Basics and the JVM", "Java Basics", "Compilation, bytecode, strings and exceptions.")],
    "DBS201": [("SQL Queries Workbook", "SQL Queries", "SELECT, JOIN, GROUP BY and HAVING with exercises."),
               ("Database Design and Normalization", "Database Design", "Keys, 1NF-3NF, transactions.")],
    "DSA150": [("Data Structures Handbook", "Data Structures", "Stacks, queues, hash tables and trees."),
               ("Algorithms and Complexity Slides", "Algorithms", "Sorting, searching, recursion and Big-O.")],
    "PY110": [("Python Fundamentals Guide", "Python Basics", "Built-in types, comprehensions and generators."),
              ("Python Practice Problems", "Python Basics", "Short exercises on lists, sets and functions.")],
    "WEB120": [("HTTP and HTML Primer", "Web Fundamentals", "Requests, methods, status codes and page structure."),
               ("CSS Flexbox and React Intro", "Frontend", "Flexbox layout, components and state.")],
}

# (course, topic, bank keyword, [indices]) - all seeded as APPROVED
APPROVED = [("JAVA101", "OOP", "oop", range(7)), ("JAVA101", "Java Basics", "java", range(4)),
            ("DBS201", "SQL Queries", "sql", [0, 1, 5]), ("DBS201", "Database Design", "sql", [2, 3, 4]),
            ("DSA150", "Data Structures", "array", range(5)), ("DSA150", "Algorithms", "algorithm", range(5)),
            ("PY110", "Python Basics", "python", range(4)),
            ("WEB120", "Web Fundamentals", "html", [0, 3]), ("WEB120", "Frontend", "html", [1, 2])]

# (course, topic, difficulty, text, options, correct index, explanation) - seeded as DRAFT for review
DRAFTS = [
    ("JAVA101", "Exceptions", "MEDIUM", "A try block returns a value and is followed by a finally block. What happens?",
     ["The finally block runs before the method returns", "The finally block is skipped",
      "The code does not compile", "The return value is discarded"], 0,
     "finally always runs when control leaves the try block, including on return."),
    ("JAVA101", "Collections", "EASY", "Which Java collection does not allow duplicate elements?",
     ["ArrayList", "HashSet", "LinkedList", "Vector"], 1, "A Set stores each element at most once."),
    ("DBS201", "SQL Joins", "MEDIUM", "Which join returns all rows from both tables, matching them where possible?",
     ["INNER JOIN", "LEFT JOIN", "FULL OUTER JOIN", "CROSS JOIN"], 2,
     "FULL OUTER JOIN keeps unmatched rows from both sides, filling the gaps with NULL."),
    ("DBS201", "Indexing", "EASY", "What does an index on a column mainly speed up?",
     ["Row inserts", "Lookups and filtering on that column", "Backups", "Schema changes"], 1,
     "Indexes speed up reads that search or filter on the indexed column; they slow writes slightly."),
    ("PY110", "Functions", "EASY", "What does a Python function return if it has no return statement?",
     ["0", "An empty string", "None", "It raises an error"], 2, "A function without return returns None."),
    ("PY110", "Functions", "MEDIUM", "Which call passes the items of the list args as separate positional arguments?",
     ["f(args)", "f(*args)", "f(**args)", "f(&args)"], 1, "A single * unpacks an iterable into positional arguments."),
    ("WEB120", "JavaScript", "MEDIUM", "What does fetch() return?",
     ["A Promise", "The response body as text", "An XMLHttpRequest object", "Nothing"], 0,
     "fetch() returns a Promise that resolves to a Response."),
    ("WEB120", "Frontend", "EASY", "Which React hook runs code after the component renders?",
     ["useState", "useMemo", "useEffect", "useRef"], 2, "useEffect runs its callback after render."),
]

# per-student accuracy by topic (fraction correct) -> varied scores and some below-50% topics
SKILL = {
    "rahul": {"OOP": 0.35, "Java Basics": 0.75, "SQL Queries": 0.67, "Database Design": 0.34,
              "Data Structures": 0.8, "Algorithms": 0.6},  # WEB120 left untaken for the demo
    "ananya": {"OOP": 0.9, "Java Basics": 1.0, "SQL Queries": 1.0, "Database Design": 0.67, "Python Basics": 0.75},
    "kevin": {"OOP": 0.6, "Java Basics": 0.5, "Data Structures": 0.4, "Algorithms": 0.3,
              "Web Fundamentals": 0.5, "Frontend": 1.0},
    "sofia": {"SQL Queries": 0.34, "Database Design": 0.67, "Data Structures": 1.0, "Algorithms": 0.8,
              "Python Basics": 1.0},
    "liam": {"OOP": 0.45, "Java Basics": 0.25, "SQL Queries": 0.67, "Database Design": 1.0,
             "Data Structures": 0.6, "Algorithms": 0.4},
    "meera": {},  # enrolled but has not attempted anything yet
    "arjun": {"Python Basics": 0.5, "Web Fundamentals": 1.0, "Frontend": 0.5, "Data Structures": 0.6,
              "Algorithms": 0.8},
    "chloe": {"Web Fundamentals": 1.0, "Frontend": 1.0, "SQL Queries": 0.34, "Database Design": 0.34},
    "daniel": {"OOP": 0.7, "Java Basics": 0.75, "Python Basics": 0.25},
    "fatima": {"SQL Queries": 1.0, "Database Design": 0.67, "Data Structures": 0.8, "Algorithms": 1.0,
               "Web Fundamentals": 0.5, "Frontend": 0.5},
    "noah": {"Python Basics": 0.75, "Web Fundamentals": 0.0, "Frontend": 0.5},
}


def simple_pdf(title: str, lines: list[str]) -> bytes:
    """A minimal, valid single-page PDF containing text (no external dependencies)."""
    def esc(s: str) -> str:
        return s.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
    body = ["BT /F1 18 Tf 72 740 Td (" + esc(title) + ") Tj ET"]
    y = 710
    for line in lines:
        body.append(f"BT /F1 12 Tf 72 {y} Td (" + esc(line) + ") Tj ET")
        y -= 20
    stream = "\n".join(body).encode("latin-1", "replace")
    objs = [b"<< /Type /Catalog /Pages 2 0 R >>", b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
            b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R "
            b"/Resources << /Font << /F1 5 0 R >> >> >>",
            b"<< /Length " + str(len(stream)).encode() + b" >>\nstream\n" + stream + b"\nendstream",
            b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"]
    out = bytearray(b"%PDF-1.4\n")
    offsets = []
    for i, o in enumerate(objs, 1):
        offsets.append(len(out))
        out += f"{i} 0 obj\n".encode() + o + b"\nendobj\n"
    xref = len(out)
    out += f"xref\n0 {len(objs) + 1}\n0000000000 65535 f \n".encode()
    out += b"".join(f"{off:010d} 00000 n \n".encode() for off in offsets)
    out += f"trailer\n<< /Size {len(objs) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()
    return bytes(out)


def bank_items(keyword: str):
    for keys, items in BANK.items():
        if keyword in keys:
            return items
    raise KeyError(keyword)


def reset(db) -> None:
    # Roles and permissions are reference data seeded by the migrations: keep them.
    keep = {"roles", "permissions", "role_permissions"}
    tables = ", ".join(t.fullname for t in reversed(Base.metadata.sorted_tables) if t.name not in keep)
    db.execute(text(f"TRUNCATE {tables} RESTART IDENTITY CASCADE"))
    db.commit()
    print("All tables truncated.")


def _email(local: str) -> str:
    return f"{local}@{DOMAIN}"


def _check_roles(db) -> None:
    """Refuse (before writing anything) if a demo email already belongs to a user with another role."""
    wanted = {_email(local): Role.ADMIN for _, local in ADMINS}
    wanted |= {_email(local): Role.INSTRUCTOR for _, _, local in INSTRUCTORS}
    wanted |= {_email(local): Role.STUDENT for _, _, local in STUDENTS}
    clashes = [f"{u.email} is {u.role.value}, expected {wanted[u.email].value}"
               for u in db.scalars(select(User).where(User.email.in_(wanted)))
               if u.role != wanted[u.email]]
    if clashes:
        raise SystemExit("Not seeding: existing accounts have a different role:\n  " + "\n  ".join(clashes))


def run(db) -> dict[str, int]:
    """Create whatever demo data is missing. Returns the number of records created per kind."""
    created: dict[str, int] = {}

    def bump(kind: str) -> None:
        created[kind] = created.get(kind, 0) + 1

    _check_roles(db)

    def user(name: str, local: str, role: Role) -> User:
        existing = db.scalar(select(User).where(User.email == _email(local)))
        if existing:  # never touch an existing account or its password
            return existing
        u = User(email=_email(local), full_name=name, hashed_password=hash_password(PASSWORDS[role]), role=role)
        db.add(u)
        db.flush()
        user_service.get_or_create_profile(db, u)   # empty profile row in the role's schema
        bump("users")
        return u

    for name, local in ADMINS:
        user(name, local, Role.ADMIN)
    instructors = {key: user(name, local, Role.INSTRUCTOR) for key, name, local in INSTRUCTORS}
    students = {key: user(name, local, Role.STUDENT) for key, name, local in STUDENTS}

    courses: dict[str, Course] = {}
    for code, title, category, desc, inst in COURSES:
        c = db.scalar(select(Course).where(Course.code == code))
        if c is None:
            c = Course(code=code, title=title, category=category, description=desc,
                       instructor_id=instructors[inst].id)
            db.add(c)
            db.flush()
            bump("courses")
        courses[code] = c

    for key, codes in ENROLL.items():
        for code in codes:
            sid, cid = students[key].id, courses[code].id
            if not db.scalar(select(Enrollment.id).where(Enrollment.student_id == sid, Enrollment.course_id == cid)):
                db.add(Enrollment(student_id=sid, course_id=cid))
                bump("enrollments")
    db.flush()

    storage = get_storage()
    for code, mats in MATERIALS.items():
        c = courses[code]
        for title, topic, desc in mats:
            if db.scalar(select(Material.id).where(Material.course_id == c.id, Material.title == title)):
                continue
            slug = title.lower().replace(" ", "-")
            data = simple_pdf(title, [f"Course: {c.title}", f"Topic: {topic}", desc,
                                      "Fictional demonstration material for LearnTrack (development only)."])
            key = f"seed/{code.lower()}/{slug}.pdf"
            storage.save(key, data, "application/pdf")
            db.add(Material(course_id=c.id, uploaded_by=c.instructor_id or instructors["priya"].id, title=title,
                            description=desc, topic=topic, original_filename=f"{slug}.pdf", storage_key=key,
                            content_type="application/pdf", size_bytes=len(data)))
            bump("materials")

    now = db_now(db)

    def question(c: Course, **fields) -> Question:
        q = db.scalar(select(Question).where(Question.course_id == c.id, Question.text == fields["text"]))
        if q is None:
            fields.setdefault("source", QuestionSource.FALLBACK)
            q = Question(course_id=c.id, created_by=c.instructor_id or instructors["priya"].id, **fields)
            db.add(q)
            db.flush()
            bump("questions")
        return q

    by_course: dict[str, list[Question]] = {}
    for code, topic, kw, idxs in APPROVED:
        c = courses[code]
        for i in idxs:
            t, opts, correct, expl, diff = bank_items(kw)[i]
            by_course.setdefault(code, []).append(question(
                c, text=t, options=opts, correct_option=correct, explanation=expl, topic=topic,
                difficulty=Difficulty(diff), status=QuestionStatus.APPROVED, reviewed_by=c.instructor_id,
                reviewed_at=now))

    # drafts waiting in each instructor's review queue (hand-written for the demo, so source=MANUAL)
    for code, topic, diff, text_, opts, correct, expl in DRAFTS:
        question(courses[code], text=text_, options=opts, correct_option=correct, explanation=expl, topic=topic,
                 difficulty=Difficulty(diff), status=QuestionStatus.DRAFT, source=QuestionSource.MANUAL)
    # one rejected example
    question(courses["JAVA101"], text="Java is a ___ language?",
             options=["compiled-to-bytecode", "assembly", "markup", "query"], correct_option=0,
             explanation=bank_items("java")[0][3], topic="Java Basics", difficulty=Difficulty.EASY,
             status=QuestionStatus.REJECTED, reviewed_by=courses["JAVA101"].instructor_id, reviewed_at=now)

    def assessment(code, title, desc, minutes, passing, qs, release=AnswerRelease.IMMEDIATELY, published=True,
                   max_attempts=1, available_from=None, available_until=None) -> Assessment:
        c = courses[code]
        a = db.scalar(select(Assessment).where(Assessment.course_id == c.id, Assessment.title == title))
        if a is not None:
            return a
        a = Assessment(course_id=c.id, created_by=c.instructor_id or instructors["priya"].id, title=title,
                       description=desc, duration_minutes=minutes, passing_percentage=passing,
                       is_published=published, published_at=now if published else None, show_answers_after=release,
                       max_attempts=max_attempts, available_from=available_from, available_until=available_until)
        db.add(a)
        db.flush()
        for pos, q in enumerate(qs, 1):
            db.add(AssessmentQuestion(assessment_id=a.id, question_id=q.id, position=pos))
        bump("assessments")
        return a

    opened = now - timedelta(days=14)
    quizzes = [
        assessment("JAVA101", "OOP & Java Basics Quiz", "Covers OOP principles and Java fundamentals.", 15, 60,
                   by_course["JAVA101"], available_from=opened),
        assessment("DBS201", "SQL Fundamentals Test", "Querying and database design.", 20, 50, by_course["DBS201"],
                   available_from=opened),
        assessment("DSA150", "Data Structures Checkpoint", "Data structures and algorithm basics. Answers are not "
                   "revealed for this checkpoint.", 20, 50, by_course["DSA150"], release=AnswerRelease.NEVER,
                   max_attempts=2, available_from=opened),
        assessment("PY110", "Python Basics Quiz", "Types, sets, generators and comprehensions.", 10, 50,
                   by_course["PY110"], max_attempts=2, available_from=opened),
        assessment("WEB120", "Web Fundamentals Quiz", "HTTP, CSS layout, JavaScript and React basics.", 10, 50,
                   by_course["WEB120"], available_from=opened),
    ]
    assessment("DSA150", "Algorithms Final", "Opens in three days.", 30, 60,
               [q for q in by_course["DSA150"] if q.topic == "Algorithms"], available_from=now + timedelta(days=3),
               available_until=now + timedelta(days=10))
    assessment("JAVA101", "Exceptions Practice (draft)", "Not yet published.", 10, 50,
               [q for q in by_course["JAVA101"] if q.topic == "Java Basics"], published=False)
    db.commit()

    # completed attempts, graded by the real grading service, backdated to build a score history.
    # A student who already has any attempt on an assessment is left alone.
    rng = random.Random(42)
    day = 13
    for quiz in quizzes:
        code = next(k for k, v in courses.items() if v.id == quiz.course_id)
        topics = {link.question.topic for link in quiz.question_links}
        for key, skills in SKILL.items():
            s = students[key]
            if code not in ENROLL[key] or not topics & set(skills):
                continue
            if db.scalar(select(func.count()).select_from(AssessmentAttempt).where(
                    AssessmentAttempt.assessment_id == quiz.id, AssessmentAttempt.student_id == s.id)):
                continue
            attempt = timer_service.start_attempt(db, quiz, s)
            answers = []
            by_topic: dict[str, list[Question]] = {}
            for link in quiz.question_links:
                by_topic.setdefault(link.question.topic, []).append(link.question)
            for topic, qs in by_topic.items():
                n_right = round(skills.get(topic, 0.5) * len(qs))
                order = qs[:]
                rng.shuffle(order)
                for i, q in enumerate(order):
                    pick = q.correct_option if i < n_right else (q.correct_option + 1 + rng.randrange(3)) % 4
                    answers.append(AnswerIn(question_id=q.id, selected_option=pick))
            grading_service.grade_attempt(db, attempt.id, answers)
            started = now - timedelta(days=day, hours=rng.randrange(1, 8))
            spent = timedelta(minutes=rng.randrange(3, quiz.duration_minutes))
            db.execute(text("UPDATE assessment_attempts SET started_at=:s, expires_at=:e, submitted_at=:d "
                            "WHERE id=:id"), {"s": started, "e": started + timedelta(minutes=quiz.duration_minutes),
                                              "d": started + spent, "id": attempt.id})
            db.execute(text("UPDATE results SET graded_at=:d WHERE attempt_id=:id"),
                       {"d": started + spent, "id": attempt.id})
            db.commit()
            bump("graded attempts")
            day = max(1, day - 1)

    # Course content: one module per material topic, only for courses that have no modules yet.
    from urllib.parse import quote_plus
    from app.models import CourseModule, Lesson
    for code, items in MATERIALS.items():
        course = db.scalar(select(Course).where(Course.code == code))
        if course is None or db.scalar(select(func.count()).select_from(CourseModule)
                                       .where(CourseModule.course_id == course.id)):
            continue
        for pos, (title, topic, summary) in enumerate(items, start=1):
            module = CourseModule(course_id=course.id, title=f"Module {pos}: {topic}", description=summary,
                                  position=pos)
            db.add(module)
            db.flush()
            material = db.scalar(select(Material).where(Material.course_id == course.id, Material.title == title))
            db.add(Lesson(module_id=module.id, position=1, title=f"Read: {title}",
                          content=f"{summary}\n\nRead the attached notes, then mark this lesson as done.",
                          material_id=material.id if material else None))
            db.add(Lesson(module_id=module.id, position=2, title=f"Watch: {topic} explained",
                          content=f"Pick a short introductory video on {topic} from the search results.",
                          video_url=f"https://www.youtube.com/results?search_query={quote_plus(topic + ' tutorial')}"))
            bump("course modules")
            bump("lessons")
            bump("lessons")
        db.commit()

    # One published assignment per course (due in a week), only where the course has none.
    from app.models import Assignment
    for code, items in MATERIALS.items():
        course = db.scalar(select(Course).where(Course.code == code))
        if course is None or db.scalar(select(func.count()).select_from(Assignment)
                                       .where(Assignment.course_id == course.id)):
            continue
        topic = items[0][1]
        db.add(Assignment(course_id=course.id, created_by=course.instructor_id, title=f"{topic} exercise",
                          description=f"Apply what you learned about {topic}.",
                          instructions="Answer in your own words (300-500 words) or upload a PDF.",
                          due_at=db_now(db) + timedelta(days=7), max_marks=20, allow_late=True, is_published=True))
        bump("assignments")
    db.commit()
    return created


def _demo_code(db, key: str, role: Role) -> str | None:
    """DEVELOPMENT ONLY: a six-digit access code for a demo admin/instructor, unless one is already active."""
    from app.models import AccountAccessCode
    from app.services import access_code_service
    user = db.scalar(select(User).where(func.lower(User.email) == _email(key)))
    if user is None or user.role != role:
        return None
    active = db.scalar(select(AccountAccessCode.id).where(AccountAccessCode.user_id == user.id,
                                                          AccountAccessCode.status == "ACTIVE"))
    if active:
        return None
    _, code, _ = access_code_service.issue(db, user, None)
    db.commit()
    return code


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--reset", action="store_true", help="DEVELOPMENT ONLY: truncate ALL tables first (destructive)")
    p.add_argument("--yes", action="store_true", help="confirm --reset without prompting")
    args = p.parse_args()
    if settings.ENVIRONMENT.lower() == "production":
        sys.exit("Refusing to load development demo accounts into a production environment.")
    db = SessionLocal()
    try:
        if args.reset:
            if not args.yes:
                sys.exit("--reset deletes every row in the database. Re-run with --reset --yes to confirm.")
            reset(db)
        created = run(db)
        if created:
            print("Created: " + ", ".join(f"{n} {k}" for k, n in created.items()))
        else:
            print("Demo data already complete; nothing to add.")
        totals = {m.__name__: db.scalar(select(func.count()).select_from(m))
                  for m in (User, Course, Enrollment, Material, Question, Assessment, Result)}
        print("Database now has: " + ", ".join(f"{n} {k}" for k, n in totals.items()))
        print("\nDEVELOPMENT-ONLY demo logins (fictional accounts; never use in production):")
        print(f"  Admin       {_email('admin')} / {PASSWORDS[Role.ADMIN]}")
        print(f"  Instructor  {_email('instructor')} / {PASSWORDS[Role.INSTRUCTOR]}"
              f"  (also marcus.lee@, elena.garcia@ - same password)")
        print(f"  Student     {_email('student')} / {PASSWORDS[Role.STUDENT]}"
              f"  (also ananya.iyer@, kevin.okafor@, ... - same password)")
        print("Accounts that already existed were left unchanged, including their passwords.")
        for key, role in (("admin", Role.ADMIN), ("instructor", Role.INSTRUCTOR)):
            demo_code = _demo_code(db, key, role)
            label = role.value.lower()
            if demo_code:
                print(f"  {label.title()} access code (step 1 of {label} sign-in, permanent): {demo_code}")
            else:
                print(f"  The demo {label} already has an active access code; an admin can issue a new one "
                      "under Access codes.")
    finally:
        db.close()


if __name__ == "__main__":
    engine.dispose()
    main()
