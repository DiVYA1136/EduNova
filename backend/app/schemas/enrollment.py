from datetime import datetime

from pydantic import BaseModel, Field

from app.models.enums import EnrollmentStatus


class EnrollmentRequestCreate(BaseModel):
    course_id: int
    message: str = Field(default="", max_length=1000)


class EnrollmentDecision(BaseModel):
    note: str = Field(default="", max_length=1000)


class EnrollmentRequestOut(BaseModel):
    id: int
    student_id: int
    student_name: str
    student_email: str
    course_id: int
    course_code: str
    course_title: str
    status: EnrollmentStatus
    message: str
    decision_note: str
    decided_at: datetime | None
    created_at: datetime
