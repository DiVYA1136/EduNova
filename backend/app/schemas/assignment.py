from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field

from app.models.enums import SubmissionStatus


class AssignmentUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=10000)
    instructions: str | None = Field(default=None, max_length=20000)
    due_at: datetime | None = None
    max_marks: int | None = Field(default=None, ge=1, le=1000)
    allow_late: bool | None = None
    is_published: bool | None = None


class GradeIn(BaseModel):
    marks: Decimal = Field(ge=0, max_digits=7, decimal_places=2)
    feedback: str = Field(default="", max_length=10000)


class SubmissionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    assignment_id: int
    student_id: int
    student_name: str = ""
    student_email: str = ""
    text_answer: str
    file_name: str | None
    file_size: int | None
    submitted_at: datetime
    is_late: bool
    status: SubmissionStatus
    marks: Decimal | None
    feedback: str
    graded_at: datetime | None


class AttachmentOut(BaseModel):
    id: int
    kind: str                     # FILE | LINK
    file_name: str | None = None
    content_type: str | None = None
    size: int | None = None
    url: str | None = None
    title: str = ""
    link_type: str | None = None  # YOUTUBE | GOOGLE_DRIVE | GOOGLE_DOCS | WEB


class AssignmentOut(BaseModel):
    id: int
    course_id: int
    course_code: str
    course_title: str
    title: str
    description: str
    instructions: str
    due_at: datetime
    max_marks: int
    allow_late: bool
    is_published: bool
    attachment_name: str | None   # first file (kept for older screens)
    attachments: list[AttachmentOut] = []
    created_at: datetime
    submission_count: int = 0
    graded_count: int = 0
    my_submission: SubmissionOut | None = None
