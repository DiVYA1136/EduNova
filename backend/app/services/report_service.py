"""Reports: six datasets built from the instructor's own courses (all courses for admins), with one set of
search / filter / sort / paging rules, exported as JSON, CSV, Excel or PDF using exactly the same filters."""
import csv
import io
from dataclasses import dataclass
from datetime import date, datetime, timezone
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import (
    Answer, Assessment, AssessmentAttempt, AssessmentQuestion, Assignment, AssignmentSubmission, Course, Enrollment,
    Question, Result, SubmissionStatus, User,
)
from app.models.enums import DIFFICULTY_LABEL, Difficulty
from app.services import analytics_service
from app.utils.helpers import round2

TYPE_LABEL = {"MULTIPLE_CHOICE": "Multiple choice", "TRUE_FALSE": "True / false", "FILL_BLANK": "Fill in the blank",
              "SHORT_ANSWER": "Short answer", "DESCRIPTIVE": "Descriptive", "CODING": "Coding"}


@dataclass(frozen=True)
class Column:
    key: str
    label: str
    kind: str = "text"          # text | number | date


@dataclass(frozen=True)
class Dataset:
    title: str
    columns: tuple[Column, ...]
    search: tuple[str, ...]     # keys the search box looks in
    date_key: str | None        # key the date range applies to
    default_sort: str


def _band(pct) -> str:
    if pct is None:
        return "NO ATTEMPTS"
    return "LOW" if pct < 50 else "MEDIUM" if pct < 75 else "HIGH"


def _diff_label(d) -> str:
    if d is None:
        return ""
    if d == "MIXED":
        return "Mixed"
    v = Difficulty(d).value
    return DIFFICULTY_LABEL.get(v, v)


def _num(v):
    return float(v) if isinstance(v, Decimal) else v


# ---- dataset builders ---------------------------------------------------------------------------------------------

def _students(db: Session, course_ids: list[int]) -> list[dict]:
    rows = db.execute(
        select(User.id, User.full_name, User.email, Course.id, Course.code, Enrollment.created_at)
        .join(Enrollment, Enrollment.student_id == User.id).join(Course, Course.id == Enrollment.course_id)
        .where(Enrollment.course_id.in_(course_ids)).order_by(User.full_name, Course.code)).all()
    out = []
    for sid, name, email, cid, code, enrolled in rows:
        avg, _pass_rate, n = analytics_service._result_stats(db, Result.student_id == sid, Assessment.course_id == cid)
        passed = db.scalar(select(func.count(Result.id)).join(Assessment, Assessment.id == Result.assessment_id)
                           .where(Result.student_id == sid, Assessment.course_id == cid, Result.passed))
        topics = analytics_service.topic_performance(db, student_id=sid, course_id=cid) if n else []
        out.append({"student_name": name, "email": email, "course_id": cid, "course_code": code,
                    "attempts": n, "average_score": avg if n else None, "passed": passed,
                    "weak_topics": ", ".join(t["topic"] for t in topics if t["percentage"] < 50),
                    "strong_topics": ", ".join(t["topic"] for t in topics if t["percentage"] >= 75),
                    "band": _band(avg if n else None), "enrolled_at": enrolled})
    return out


def _courses(db: Session, course_ids: list[int]) -> list[dict]:
    out = []
    for c in db.scalars(select(Course).where(Course.id.in_(course_ids)).order_by(Course.code)):
        avg, pass_rate, n = analytics_service._result_stats(db, Assessment.course_id == c.id)
        count = lambda model, col: db.scalar(select(func.count()).select_from(model).where(col == c.id))  # noqa: E731
        out.append({"course_id": c.id, "course_code": c.code, "course_title": c.title,
                    "instructor": c.instructor.full_name if getattr(c, "instructor", None) else "",
                    "students": count(Enrollment, Enrollment.course_id),
                    "assessments": count(Assessment, Assessment.course_id),
                    "assignments": count(Assignment, Assignment.course_id),
                    "attempts": n, "average_score": avg if n else None, "pass_rate": pass_rate if n else None,
                    "status": "ACTIVE" if c.is_active else "INACTIVE", "band": _band(avg if n else None),
                    "created_at": c.created_at})
    return out


def _assignments(db: Session, course_ids: list[int]) -> list[dict]:
    out = []
    q = select(Assignment).where(Assignment.course_id.in_(course_ids)).order_by(Assignment.due_at)
    for a in db.scalars(q):
        subs, graded, avg = db.execute(
            select(func.count(), func.count().filter(AssignmentSubmission.status == SubmissionStatus.GRADED),
                   func.avg(AssignmentSubmission.marks)).where(AssignmentSubmission.assignment_id == a.id)).one()
        late = db.scalar(select(func.count()).where(AssignmentSubmission.assignment_id == a.id,
                                                    AssignmentSubmission.is_late))
        out.append({"title": a.title, "course_id": a.course_id, "course_code": a.course.code, "due_at": a.due_at,
                    "max_marks": a.max_marks, "submissions": subs, "graded": graded, "late": late,
                    "average_marks": round2(avg) if avg is not None else None,
                    "attachments": len(a.attachments),
                    "status": "PUBLISHED" if a.is_published else "DRAFT", "created_at": a.created_at})
    return out


def _assessments(db: Session, course_ids: list[int]) -> list[dict]:
    out = []
    for a in db.scalars(select(Assessment).where(Assessment.course_id.in_(course_ids))
                        .order_by(Assessment.created_at.desc())):
        avg, pass_rate, n = analytics_service._result_stats(db, Result.assessment_id == a.id)
        questions = db.scalar(select(func.count()).where(AssessmentQuestion.assessment_id == a.id))
        pending = db.scalar(select(func.count(Answer.id)).join(AssessmentAttempt, AssessmentAttempt.id == Answer.attempt_id)
                            .where(AssessmentAttempt.assessment_id == a.id, Answer.review_status == "PENDING"))
        out.append({"title": a.title, "course_id": a.course_id, "course_code": a.course.code,
                    "difficulty": _diff_label(a.difficulty), "questions": questions, "attempts": n,
                    "average_score": avg if n else None, "pass_rate": pass_rate if n else None,
                    "pending_reviews": pending, "status": "PUBLISHED" if a.is_published else "DRAFT",
                    "band": _band(avg if n else None), "created_at": a.created_at})
    return out


def _questions(db: Session, course_ids: list[int]) -> list[dict]:
    stats = dict(((qid, (n, c)) for qid, n, c in db.execute(
        select(Answer.question_id, func.count(Answer.id), func.count(Answer.id).filter(Answer.is_correct))
        .join(Question, Question.id == Answer.question_id).where(Question.course_id.in_(course_ids))
        .group_by(Answer.question_id))))
    out = []
    for q in db.scalars(select(Question).where(Question.course_id.in_(course_ids)).order_by(Question.id)):
        n, c = stats.get(q.id, (0, 0))
        out.append({"question_id": q.id, "text": q.text, "course_id": q.course_id, "course_code": q.course.code,
                    "topic": q.topic, "question_type": TYPE_LABEL.get(q.question_type, q.question_type),
                    "difficulty": _diff_label(q.difficulty), "status": q.status.value, "source": q.source.value, "marks": q.marks,
                    "times_answered": n, "correct_rate": round2(100 * c / n) if n else None,
                    "created_at": q.created_at})
    return out


def _results(db: Session, course_ids: list[int]) -> list[dict]:
    rows = db.execute(
        select(Result, User.full_name, Assessment.title, Assessment.difficulty, Course.id, Course.code)
        .join(User, User.id == Result.student_id).join(Assessment, Assessment.id == Result.assessment_id)
        .join(Course, Course.id == Assessment.course_id).where(Course.id.in_(course_ids))
        .order_by(Result.graded_at.desc())).all()
    return [{"student_name": name, "assessment": title, "course_id": cid, "course_code": code,
             "difficulty": _diff_label(diff), "score": r.score, "max_score": r.max_score,
             "percentage": float(r.percentage), "status": "PASSED" if r.passed else "FAILED",
             "final": "Yes" if r.is_final else "Awaiting review", "band": _band(float(r.percentage)),
             "graded_at": r.graded_at} for r, name, title, diff, cid, code in rows]


C = Column
DATASETS: dict[str, tuple[Dataset, callable]] = {
    "students": (Dataset("Students", (C("student_name", "Student"), C("email", "Email"), C("course_code", "Course"),
                                      C("attempts", "Attempts", "number"), C("average_score", "Average %", "number"),
                                      C("passed", "Passed", "number"), C("weak_topics", "Weak topics"),
                                      C("strong_topics", "Strong topics"), C("band", "Performance"),
                                      C("enrolled_at", "Enrolled", "date")),
                         ("student_name", "email", "course_code", "weak_topics", "strong_topics"), "enrolled_at",
                         "student_name"), _students),
    "courses": (Dataset("Courses", (C("course_code", "Code"), C("course_title", "Course"), C("instructor", "Instructor"),
                                    C("students", "Students", "number"), C("assessments", "Assessments", "number"),
                                    C("assignments", "Assignments", "number"), C("attempts", "Attempts", "number"),
                                    C("average_score", "Average %", "number"), C("pass_rate", "Pass rate %", "number"),
                                    C("status", "Status"), C("created_at", "Created", "date")),
                        ("course_code", "course_title", "instructor"), "created_at", "course_code"), _courses),
    "assignments": (Dataset("Assignments", (C("title", "Assignment"), C("course_code", "Course"),
                                            C("due_at", "Deadline", "date"), C("max_marks", "Max marks", "number"),
                                            C("submissions", "Submissions", "number"), C("graded", "Graded", "number"),
                                            C("late", "Late", "number"), C("average_marks", "Average marks", "number"),
                                            C("attachments", "Attachments", "number"), C("status", "Status")),
                            ("title", "course_code"), "due_at", "due_at"), _assignments),
    "assessments": (Dataset("Assessments", (C("title", "Assessment"), C("course_code", "Course"),
                                            C("difficulty", "Difficulty"), C("questions", "Questions", "number"),
                                            C("attempts", "Attempts", "number"),
                                            C("average_score", "Average %", "number"),
                                            C("pass_rate", "Pass rate %", "number"),
                                            C("pending_reviews", "Awaiting review", "number"), C("status", "Status"),
                                            C("created_at", "Created", "date")),
                            ("title", "course_code"), "created_at", "created_at"), _assessments),
    "questions": (Dataset("Questions", (C("question_id", "ID", "number"), C("text", "Question"),
                                        C("course_code", "Course"), C("topic", "Topic"), C("question_type", "Type"),
                                        C("difficulty", "Difficulty"), C("status", "Status"), C("source", "Source"),
                                        C("marks", "Marks", "number"), C("times_answered", "Answers", "number"),
                                        C("correct_rate", "Correct %", "number"), C("created_at", "Created", "date")),
                          ("text", "topic", "course_code"), "created_at", "question_id"), _questions),
    "results": (Dataset("Results", (C("student_name", "Student"), C("assessment", "Assessment"),
                                    C("course_code", "Course"), C("difficulty", "Difficulty"),
                                    C("score", "Score", "number"), C("max_score", "Out of", "number"),
                                    C("percentage", "Percentage", "number"), C("status", "Result"),
                                    C("final", "Final"), C("graded_at", "Graded", "date")),
                        ("student_name", "assessment", "course_code"), "graded_at", "graded_at"), _results),
}


# ---- filtering, sorting -------------------------------------------------------------------------------------------

@dataclass
class Filters:
    search: str = ""
    course_id: int | None = None
    topic: str = ""
    difficulty: str = ""
    question_type: str = ""
    status: str = ""
    band: str = ""
    date_from: date | None = None
    date_to: date | None = None


def _as_date(v) -> date | None:
    if isinstance(v, datetime):
        return (v if v.tzinfo else v.replace(tzinfo=timezone.utc)).astimezone(timezone.utc).date()
    return v if isinstance(v, date) else None


def difficulty_label(value: str) -> str:
    """Accept EASY/MEDIUM/HARD, Basic/Intermediate/Hard or Mixed; return the label rows carry."""
    v = value.strip()
    if v.upper() == "MIXED":
        return "Mixed"
    return _diff_label(Difficulty(v.upper()))


def type_label(value: str) -> str:
    v = value.strip().upper()
    return TYPE_LABEL.get(v, value.strip())


def apply(ds: Dataset, rows: list[dict], f: Filters) -> list[dict]:
    keys = {c.key for c in ds.columns} | set(rows[0]) if rows else set()
    out = rows
    if f.search.strip():
        s = f.search.strip().lower()
        out = [r for r in out if any(s in str(r.get(k) or "").lower() for k in ds.search)]
    if f.course_id is not None and "course_id" in keys:
        out = [r for r in out if r.get("course_id") == f.course_id]
    if f.topic.strip() and "topic" in keys:
        out = [r for r in out if str(r.get("topic", "")).lower() == f.topic.strip().lower()]
    if f.difficulty.strip() and "difficulty" in keys:
        label = difficulty_label(f.difficulty)
        out = [r for r in out if r.get("difficulty") == label]
    if f.question_type.strip() and "question_type" in keys:
        label = type_label(f.question_type)
        out = [r for r in out if r.get("question_type") == label]
    if f.status.strip() and "status" in keys:
        out = [r for r in out if str(r.get("status", "")).upper() == f.status.strip().upper()]
    if f.band.strip() and "band" in keys:
        out = [r for r in out if r.get("band") == f.band.strip().upper()]
    if ds.date_key and (f.date_from or f.date_to):
        def inside(r):
            d = _as_date(r.get(ds.date_key))
            return d is not None and (not f.date_from or d >= f.date_from) and (not f.date_to or d <= f.date_to)
        out = [r for r in out if inside(r)]
    return out


def sort(ds: Dataset, rows: list[dict], key: str | None, order: str) -> list[dict]:
    key = key or ds.default_sort
    desc = order == "desc"
    present = [r for r in rows if r.get(key) is not None]
    missing = [r for r in rows if r.get(key) is None]
    present.sort(key=lambda r: (r[key].lower() if isinstance(r[key], str) else r[key]), reverse=desc)
    return present + missing                     # empty values always last


def build(db: Session, dataset: str, course_ids: list[int], f: Filters, sort_key: str | None, order: str) -> list[dict]:
    ds, builder = DATASETS[dataset]
    rows = builder(db, course_ids) if course_ids else []
    return sort(ds, apply(ds, rows, f), sort_key, order)


# ---- exports ------------------------------------------------------------------------------------------------------

_FORMULA_START = ("=", "+", "-", "@", "\t", "\r")


def cell_text(v) -> str:
    if v is None:
        return ""
    if isinstance(v, datetime):
        return v.astimezone(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    if isinstance(v, float):
        return f"{v:g}"
    return str(v)


def safe(v):
    """Text that a spreadsheet would run as a formula is stored with a leading apostrophe."""
    if isinstance(v, str) and v.startswith(_FORMULA_START):
        return "'" + v
    return v


def to_csv(ds: Dataset, rows: list[dict]) -> bytes:
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow([c.label for c in ds.columns])
    for r in rows:
        w.writerow([safe(cell_text(_num(r.get(c.key)))) for c in ds.columns])
    return ("\ufeff" + buf.getvalue()).encode("utf-8")          # BOM so Excel opens UTF-8 correctly


def to_xlsx(ds: Dataset, rows: list[dict]) -> bytes:
    from openpyxl import Workbook
    from openpyxl.styles import Font

    wb = Workbook()
    ws = wb.active
    ws.title = ds.title[:31]
    ws.append([c.label for c in ds.columns])
    for cell in ws[1]:
        cell.font = Font(bold=True)
    for r in rows:
        line = []
        for c in ds.columns:
            v = _num(r.get(c.key))
            if isinstance(v, datetime):
                v = v.astimezone(timezone.utc).replace(tzinfo=None)
            line.append(safe(v) if isinstance(v, str) else v)
        ws.append(line)
        for cell in ws[ws.max_row]:
            if isinstance(cell.value, str):
                cell.data_type = "s"                              # never a formula
    for i, c in enumerate(ds.columns, start=1):
        width = max([len(c.label)] + [len(cell_text(_num(r.get(c.key)))) for r in rows[:500]])
        ws.column_dimensions[ws.cell(1, i).column_letter].width = min(max(width + 2, 8), 60)
        if c.kind == "date":
            for row in ws.iter_rows(min_row=2, min_col=i, max_col=i):
                row[0].number_format = "yyyy-mm-dd hh:mm"
    ws.freeze_panes = "A2"
    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()


def to_pdf(ds: Dataset, rows: list[dict], subtitle: str) -> bytes:
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4, landscape
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.lib.units import mm
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
    from xml.sax.saxutils import escape

    styles = getSampleStyleSheet()
    small = styles["BodyText"].clone("small", fontSize=7, leading=8.5)
    head = styles["BodyText"].clone("head", fontSize=7, leading=8.5, fontName="Helvetica-Bold")
    out = io.BytesIO()
    doc = SimpleDocTemplate(out, pagesize=landscape(A4), leftMargin=10 * mm, rightMargin=10 * mm,
                            topMargin=10 * mm, bottomMargin=10 * mm, title=f"{ds.title} report")
    data = [[Paragraph(escape(c.label), head) for c in ds.columns]]
    for r in rows:
        data.append([Paragraph(escape(cell_text(_num(r.get(c.key))))[:600], small) for c in ds.columns])
    table = Table(data, repeatRows=1, colWidths=[doc.width / len(ds.columns)] * len(ds.columns))
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#e2e8f0")),
        ("GRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#cbd5e1")),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f8fafc")]),
    ]))
    story = [Paragraph(escape(f"{ds.title} report"), styles["Title"]),
             Paragraph(escape(subtitle), styles["BodyText"]), Spacer(1, 4 * mm), table]
    if not rows:
        story[-1] = Paragraph("No rows match these filters.", styles["BodyText"])
    doc.build(story)
    return out.getvalue()
