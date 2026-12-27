"""Assignments: created by the course's instructor, submitted by enrolled students, graded with feedback."""
import json
import os
import uuid
from datetime import datetime, timedelta
from urllib.parse import quote, urlsplit

from fastapi import APIRouter, Depends, File, Form, HTTPException, Response, UploadFile, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.config import settings
from app.database import get_db
from app.dependencies import ensure_course_access, get_current_user, require_student
from app.models import (
    Assignment, AssignmentAttachment, AssignmentSubmission, Course, Enrollment, Role, SubmissionStatus, User,
)
from app.schemas.assignment import AssignmentOut, AssignmentUpdate, AttachmentOut, GradeIn, SubmissionOut
from app.services.audit_service import audit
from app.services.material_service import get_storage
from app.services.notification_service import notify
from app.utils.helpers import db_now
from app.utils.validators import (
    ALLOWED_EXTENSIONS, ASSIGNMENT_EXTENSIONS, VIDEO_EXTENSIONS, assignment_limit_bytes, validate_assignment_file,
    validate_upload,
)

router = APIRouter(prefix="/api", tags=["assignments"])


def _store(file: UploadFile | None, prefix: str) -> tuple[str, str, str, int] | None:
    """Validate and save an optional upload. Returns (key, filename, content_type, size) or None."""
    if file is None or not file.filename:
        return None
    limit = settings.MAX_UPLOAD_MB * 1024 * 1024
    data = file.file.read(limit + 1)
    ext = validate_upload(file.filename, len(data), data[:8])
    key = f"{prefix}/{uuid.uuid4().hex}{ext}"
    get_storage().save(key, data, ALLOWED_EXTENSIONS[ext])
    return key, os.path.basename(file.filename)[:255], ALLOWED_EXTENSIONS[ext], len(data)


def _download(key: str, name: str, content_type: str, inline: bool = False) -> Response:
    disposition = "inline" if inline else "attachment"
    return Response(content=get_storage().read(key), media_type=content_type, headers={
        "Content-Disposition": f"{disposition}; filename*=UTF-8''{quote(name)}", "X-Content-Type-Options": "nosniff"})


# ---- attachments (files and links) -------------------------------------------------------------------------------

def link_type(url: str) -> str:
    host = (urlsplit(url).hostname or "").lower()
    if host in ("youtu.be", "youtube.com") or host.endswith(".youtube.com"):
        return "YOUTUBE"
    if host == "drive.google.com":
        return "GOOGLE_DRIVE"
    if host == "docs.google.com":
        return "GOOGLE_DOCS"
    return "WEB"


_LINK_TITLES = {"YOUTUBE": "YouTube video", "GOOGLE_DRIVE": "Google Drive link", "GOOGLE_DOCS": "Google Docs link"}


def _parse_links(raw: str) -> list[dict]:
    """links form field: JSON list of {"url", "title"?}. Only http(s) addresses are accepted."""
    if not raw or not raw.strip():
        return []
    try:
        items = json.loads(raw)
    except ValueError:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "links must be a JSON list") from None
    if not isinstance(items, list) or len(items) > 20:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "links must be a list of at most 20 links")
    out = []
    for it in items:
        url = str((it or {}).get("url", "") if isinstance(it, dict) else it).strip()
        parts = urlsplit(url)
        if parts.scheme not in ("http", "https") or not parts.hostname or len(url) > 2000 \
                or parts.username or parts.password:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY,
                                f"'{url[:80]}' is not a valid web link (it must start with http:// or https://)")
        title = str(it.get("title", "") if isinstance(it, dict) else "").strip()[:200]
        out.append({"url": url, "title": title or _LINK_TITLES.get(link_type(url), parts.hostname)})
    return out


def _read_files(files: list[UploadFile], existing: int) -> list[tuple[str, bytes]]:
    files = [f for f in files if f is not None and f.filename]
    if existing + len(files) > settings.MAX_ASSIGNMENT_FILES:
        raise HTTPException(status.HTTP_400_BAD_REQUEST,
                            f"An assignment can have at most {settings.MAX_ASSIGNMENT_FILES} files "
                            f"({existing} already attached)")
    out = []
    for f in files:
        data = f.file.read(assignment_limit_bytes(f.filename) + 1)
        validate_assignment_file(f.filename, len(data), data[:16])
        out.append((f.filename, data))
    return out


def _attach(db: Session, a: Assignment, files: list[tuple[str, bytes]], links: list[dict]) -> list[str]:
    """Store validated files and add attachment rows; returns the storage keys written (to undo on failure)."""
    pos = max([x.position for x in a.attachments], default=-1) + 1
    keys = []
    for name, data in files:
        ext = os.path.splitext(name)[1].lower()
        key = f"assignments/{a.course_id}/{uuid.uuid4().hex}{ext}"
        get_storage().save(key, data, ASSIGNMENT_EXTENSIONS[ext])
        keys.append(key)
        a.attachments.append(AssignmentAttachment(kind="FILE", storage_key=key, file_name=os.path.basename(name)[:255],
                                                  content_type=ASSIGNMENT_EXTENSIONS[ext], size=len(data),
                                                  title=os.path.basename(name)[:200], position=pos))
        pos += 1
    for link in links:
        a.attachments.append(AssignmentAttachment(kind="LINK", url=link["url"], title=link["title"], position=pos))
        pos += 1
    return keys


def _att_out(x: AssignmentAttachment) -> AttachmentOut:
    return AttachmentOut(id=x.id, kind=x.kind, file_name=x.file_name, content_type=x.content_type, size=x.size,
                         url=x.url, title=x.title, link_type=link_type(x.url) if x.kind == "LINK" else None)


def _sub_out(s: AssignmentSubmission) -> SubmissionOut:
    out = SubmissionOut.model_validate(s)
    return out.model_copy(update={"student_name": s.student.full_name, "student_email": s.student.email})


def _out(db: Session, a: Assignment, user: User) -> AssignmentOut:
    counts = db.execute(select(func.count(), func.count().filter(AssignmentSubmission.status == SubmissionStatus.GRADED))
                        .where(AssignmentSubmission.assignment_id == a.id)).one()
    mine = None
    if user.role == Role.STUDENT:
        s = db.scalar(select(AssignmentSubmission).where(AssignmentSubmission.assignment_id == a.id,
                                                         AssignmentSubmission.student_id == user.id))
        mine = _sub_out(s) if s else None
    return AssignmentOut(id=a.id, course_id=a.course_id, course_code=a.course.code, course_title=a.course.title,
                         title=a.title, description=a.description, instructions=a.instructions, due_at=a.due_at,
                         max_marks=a.max_marks, allow_late=a.allow_late, is_published=a.is_published,
                         attachment_name=next((x.file_name for x in a.attachments if x.kind == "FILE"), None),
                         attachments=[_att_out(x) for x in a.attachments], created_at=a.created_at,
                         submission_count=counts[0] if user.role != Role.STUDENT else 0,
                         graded_count=counts[1] if user.role != Role.STUDENT else 0, my_submission=mine)


def _assignment(db: Session, assignment_id: int, user: User, manage: bool = False) -> Assignment:
    a = db.get(Assignment, assignment_id)
    if a is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Assignment not found")
    ensure_course_access(db, a.course_id, user, manage=manage)
    if user.role == Role.STUDENT and not a.is_published:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Assignment not found")
    return a


@router.get("/assignments/mine", response_model=list[AssignmentOut])
def my_assignments(user: User = Depends(require_student), db: Session = Depends(get_db)):
    """Published assignments across the student's enrolled, active courses, soonest deadline first."""
    rows = db.scalars(select(Assignment).join(Course).join(Enrollment, Enrollment.course_id == Course.id)
                      .where(Enrollment.student_id == user.id, Course.is_active, Assignment.is_published)
                      .order_by(Assignment.due_at, Assignment.id)).all()
    return [_out(db, a, user) for a in rows]


@router.get("/courses/{course_id}/assignments", response_model=list[AssignmentOut])
def list_assignments(course_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    ensure_course_access(db, course_id, user)
    q = select(Assignment).where(Assignment.course_id == course_id).order_by(Assignment.due_at, Assignment.id)
    if user.role == Role.STUDENT:
        q = q.where(Assignment.is_published)
    return [_out(db, a, user) for a in db.scalars(q)]


@router.post("/courses/{course_id}/assignments", response_model=AssignmentOut, status_code=status.HTTP_201_CREATED)
def create_assignment(
    course_id: int,
    title: str = Form(..., min_length=1, max_length=200),
    description: str = Form("", max_length=10000),
    instructions: str = Form("", max_length=20000),
    due_at: datetime = Form(...),
    max_marks: int = Form(..., ge=1, le=1000),
    allow_late: bool = Form(False),
    is_published: bool = Form(True),
    file: UploadFile | None = File(None),
    files: list[UploadFile] = File(default_factory=list),
    links: str = Form("", max_length=50000),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    course = ensure_course_access(db, course_id, user, manage=True)
    if due_at.tzinfo is None:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "due_at must include a timezone")
    link_rows = _parse_links(links)
    uploads = _read_files(([file] if file is not None else []) + list(files), existing=0)
    a = Assignment(course_id=course_id, created_by=user.id, title=title.strip(), description=description.strip(),
                   instructions=instructions.strip(), due_at=due_at, max_marks=max_marks, allow_late=allow_late,
                   is_published=is_published)
    db.add(a)
    stored = _attach(db, a, uploads, link_rows)
    try:
        db.flush()
        if is_published:
            students = db.scalars(select(Enrollment.student_id).where(Enrollment.course_id == course_id)).all()
            notify(db, students, "assignment.new", f"New assignment in {course.code}: {a.title}",
                   f"Due {due_at:%d %b %Y %H:%M} UTC.", "/student/assignments")
        audit(db, user, "assignment.create", "assignment", a.id, course_id=course_id)
        db.commit()
    except Exception:
        db.rollback()
        for key in stored:
            get_storage().delete(key)
        raise
    db.refresh(a)
    return _out(db, a, user)


@router.post("/assignments/{assignment_id}/attachments", response_model=AssignmentOut)
def add_attachments(assignment_id: int, files: list[UploadFile] = File(default_factory=list),
                    links: str = Form("", max_length=50000), user: User = Depends(get_current_user),
                    db: Session = Depends(get_db)):
    a = _assignment(db, assignment_id, user, manage=True)
    link_rows = _parse_links(links)
    uploads = _read_files(list(files), existing=sum(x.kind == "FILE" for x in a.attachments))
    if not uploads and not link_rows:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Choose at least one file or link to add")
    stored = _attach(db, a, uploads, link_rows)
    try:
        audit(db, user, "assignment.update", "assignment", a.id, added_files=len(uploads), added_links=len(link_rows))
        db.commit()
    except Exception:
        db.rollback()
        for key in stored:
            get_storage().delete(key)
        raise
    db.refresh(a)
    return _out(db, a, user)


@router.delete("/assignments/{assignment_id}/attachments/{attachment_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_attachment(assignment_id: int, attachment_id: int, user: User = Depends(get_current_user),
                      db: Session = Depends(get_db)):
    a = _assignment(db, assignment_id, user, manage=True)
    x = next((x for x in a.attachments if x.id == attachment_id), None)
    if x is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Attachment not found")
    key = x.storage_key
    a.attachments.remove(x)
    audit(db, user, "assignment.update", "assignment", a.id, removed=x.file_name or x.url)
    db.commit()
    if key:
        get_storage().delete(key)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/assignments/{assignment_id}/attachments/{attachment_id}")
def download_attachment_file(assignment_id: int, attachment_id: int, user: User = Depends(get_current_user),
                             db: Session = Depends(get_db)):
    """Files open for the course's students, instructor and admins; videos and images are served inline."""
    a = _assignment(db, assignment_id, user)
    x = next((x for x in a.attachments if x.id == attachment_id and x.kind == "FILE"), None)
    if x is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Attachment not found")
    ext = os.path.splitext(x.file_name or "")[1].lower()
    inline = ext in VIDEO_EXTENSIONS or (x.content_type or "").startswith("image/")
    return _download(x.storage_key, x.file_name, x.content_type, inline=inline)


@router.get("/assignments/{assignment_id}", response_model=AssignmentOut)
def get_assignment(assignment_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return _out(db, _assignment(db, assignment_id, user), user)


@router.put("/assignments/{assignment_id}", response_model=AssignmentOut)
def update_assignment(assignment_id: int, data: AssignmentUpdate, user: User = Depends(get_current_user),
                      db: Session = Depends(get_db)):
    a = _assignment(db, assignment_id, user, manage=True)
    fields = {k: v for k, v in data.model_dump(exclude_unset=True).items() if v is not None}
    if "due_at" in fields and fields["due_at"].tzinfo is None:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "due_at must include a timezone")
    newly_published = fields.get("is_published") is True and not a.is_published
    for k, v in fields.items():
        setattr(a, k, v.strip() if isinstance(v, str) else v)
    if newly_published:
        students = db.scalars(select(Enrollment.student_id).where(Enrollment.course_id == a.course_id)).all()
        notify(db, students, "assignment.new", f"New assignment in {a.course.code}: {a.title}",
               f"Due {a.due_at:%d %b %Y %H:%M} UTC.", "/student/assignments")
    audit(db, user, "assignment.update", "assignment", a.id, changed=sorted(fields))
    db.commit()
    db.refresh(a)
    return _out(db, a, user)


@router.delete("/assignments/{assignment_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_assignment(assignment_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    a = _assignment(db, assignment_id, user, manage=True)
    if db.scalar(select(func.count()).select_from(AssignmentSubmission)
                 .where(AssignmentSubmission.assignment_id == a.id)):
        raise HTTPException(status.HTTP_409_CONFLICT,
                            "Students have submitted work for this assignment; unpublish it instead of deleting")
    keys = [x.storage_key for x in a.attachments if x.storage_key]
    audit(db, user, "assignment.delete", "assignment", a.id, title=a.title)
    db.delete(a)
    db.commit()
    for key in keys:
        get_storage().delete(key)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/assignments/{assignment_id}/attachment")
def download_attachment(assignment_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    a = _assignment(db, assignment_id, user)
    first = next((x for x in a.attachments if x.kind == "FILE"), None)   # older screens and links
    if first is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "This assignment has no attachment")
    return _download(first.storage_key, first.file_name, first.content_type)


@router.post("/assignments/{assignment_id}/submit", response_model=SubmissionOut)
def submit(assignment_id: int, text_answer: str = Form("", max_length=50000), file: UploadFile | None = File(None),
           user: User = Depends(require_student), db: Session = Depends(get_db)):
    a = _assignment(db, assignment_id, user)
    if not text_answer.strip() and (file is None or not file.filename):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Write an answer or attach a file")
    now = db_now(db)
    late = now > a.due_at + timedelta(seconds=settings.SUBMIT_GRACE_SECONDS)
    if late and not a.allow_late:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "The deadline has passed and late submissions are not accepted")
    sub = db.scalar(select(AssignmentSubmission).where(AssignmentSubmission.assignment_id == a.id,
                                                       AssignmentSubmission.student_id == user.id).with_for_update())
    if sub is not None and sub.status == SubmissionStatus.GRADED:
        raise HTTPException(status.HTTP_409_CONFLICT, "This submission has already been graded")
    stored = _store(file, f"submissions/{a.id}")
    old_key = None
    if sub is None:
        sub = AssignmentSubmission(assignment_id=a.id, student_id=user.id)
        db.add(sub)
    sub.text_answer, sub.submitted_at, sub.is_late = text_answer.strip(), now, late
    if stored:
        old_key = sub.file_key
        sub.file_key, sub.file_name, sub.file_type, sub.file_size = stored
    try:
        db.commit()
    except Exception:
        db.rollback()
        if stored:
            get_storage().delete(stored[0])
        raise
    if old_key:
        get_storage().delete(old_key)
    db.refresh(sub)
    return _sub_out(sub)


@router.get("/assignments/{assignment_id}/submissions", response_model=list[SubmissionOut])
def list_submissions(assignment_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if user.role == Role.STUDENT:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "You do not have permission to perform this action")
    a = _assignment(db, assignment_id, user, manage=True)
    rows = db.scalars(select(AssignmentSubmission).join(User, User.id == AssignmentSubmission.student_id)
                      .where(AssignmentSubmission.assignment_id == a.id).order_by(User.full_name)).all()
    return [_sub_out(s) for s in rows]


def _submission(db: Session, submission_id: int) -> AssignmentSubmission:
    s = db.get(AssignmentSubmission, submission_id)
    if s is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Submission not found")
    return s


@router.get("/assignment-submissions/{submission_id}/file")
def download_submission(submission_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    s = _submission(db, submission_id)
    if user.role == Role.STUDENT:
        if s.student_id != user.id:
            raise HTTPException(status.HTTP_403_FORBIDDEN, "You do not have access to this submission")
    else:
        ensure_course_access(db, s.assignment.course_id, user, manage=True)
    if not s.file_key:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "This submission has no file")
    return _download(s.file_key, s.file_name, s.file_type)


@router.post("/assignment-submissions/{submission_id}/grade", response_model=SubmissionOut)
def grade(submission_id: int, data: GradeIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if user.role == Role.STUDENT:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "You do not have permission to perform this action")
    s = _submission(db, submission_id)
    a = s.assignment
    ensure_course_access(db, a.course_id, user, manage=True)
    if data.marks > a.max_marks:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, f"Marks cannot exceed {a.max_marks}")
    s.marks, s.feedback, s.status = data.marks, data.feedback.strip(), SubmissionStatus.GRADED
    s.graded_by, s.graded_at = user.id, db_now(db)
    notify(db, [s.student_id], "assignment.graded", f"Graded: {a.title}",
           f"You scored {data.marks:g} / {a.max_marks}.", "/student/assignments")
    audit(db, user, "assignment.grade", "assignment_submission", s.id, assignment_id=a.id, marks=float(data.marks))
    db.commit()
    db.refresh(s)
    return _sub_out(s)
