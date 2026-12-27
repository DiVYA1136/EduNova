"""Assessment schemas.

Staff schemas (AssessmentOut) embed QuestionOut, which includes the answer key.
Student schemas (StudentAssessmentOut, StudentQuestionOut, AttemptOut) have NO answer fields at all,
so the answer key cannot leak through serialization by mistake.
"""
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.models.enums import AnswerRelease, AttemptStatus
from app.schemas.question import NewQuestionIn, QuestionOut


def _difficulty(v):
    """Accept Basic / Intermediate / Hard / Mixed as well as the stored names; "" means none."""
    if v is None or (isinstance(v, str) and not v.strip()):
        return None
    if isinstance(v, str):
        u = v.strip().upper()
        return {"BASIC": "EASY", "INTERMEDIATE": "MEDIUM"}.get(u, u)
    return v


class AssessmentFields(BaseModel):
    title: str = Field(min_length=2, max_length=200)
    description: str = Field(default="", max_length=5000)
    duration_minutes: int = Field(ge=1, le=300)
    passing_percentage: float = Field(ge=0, le=100)
    available_from: datetime | None = None
    available_until: datetime | None = None
    show_answers_after: AnswerRelease = AnswerRelease.IMMEDIATELY
    max_attempts: int = Field(default=1, ge=1, le=10)
    difficulty: Literal["EASY", "MEDIUM", "HARD", "MIXED"] | None = None

    _diff = field_validator("difficulty", mode="before")(classmethod(lambda cls, v: _difficulty(v)))

    @model_validator(mode="after")
    def _window(self):
        if self.available_from and self.available_until and self.available_until <= self.available_from:
            raise ValueError("available_until must be after available_from")
        if self.show_answers_after == AnswerRelease.AFTER_CLOSE and not self.available_until:
            raise ValueError("AFTER_CLOSE answer release requires available_until")
        return self


class AssessmentCreate(AssessmentFields):
    course_id: int
    question_ids: list[int] = Field(default_factory=list, max_length=200)
    # Questions generated with Gemini or written by the instructor in the builder; saved with the assessment.
    new_questions: list[NewQuestionIn] = Field(default_factory=list, max_length=200)
    publish: bool = False


class AssessmentUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=2, max_length=200)
    description: str | None = Field(default=None, max_length=5000)
    duration_minutes: int | None = Field(default=None, ge=1, le=300)
    passing_percentage: float | None = Field(default=None, ge=0, le=100)
    available_from: datetime | None = None
    available_until: datetime | None = None
    show_answers_after: AnswerRelease | None = None
    max_attempts: int | None = Field(default=None, ge=1, le=10)
    difficulty: Literal["EASY", "MEDIUM", "HARD", "MIXED"] | None = None

    _diff = field_validator("difficulty", mode="before")(classmethod(lambda cls, v: _difficulty(v)))


class QuestionSelection(BaseModel):
    question_ids: list[int] = Field(max_length=200)
    new_questions: list[NewQuestionIn] = Field(default_factory=list, max_length=200)


class AssessmentSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    course_id: int
    course_title: str = ""
    title: str
    description: str
    duration_minutes: int
    passing_percentage: float
    available_from: datetime | None
    available_until: datetime | None
    show_answers_after: AnswerRelease
    max_attempts: int
    difficulty: str | None = None
    is_published: bool
    published_at: datetime | None
    total_questions: int
    attempt_count: int = 0
    created_at: datetime


class AssessmentOut(AssessmentSummary):
    questions: list[QuestionOut] = []


class StudentQuestionOut(BaseModel):
    """What a student sees while answering: no answer key, accepted answers or model answer."""
    id: int
    question_type: str = "MULTIPLE_CHOICE"
    text: str
    options: list[str]
    topic: str
    position: int
    marks: int = 1
    language: str | None = None


class LastResultBrief(BaseModel):
    attempt_id: int
    percentage: float
    passed: bool
    status: AttemptStatus


class StudentAssessmentOut(BaseModel):
    id: int
    course_id: int
    course_title: str
    title: str
    description: str
    duration_minutes: int
    passing_percentage: float
    total_questions: int
    available_from: datetime | None
    available_until: datetime | None
    max_attempts: int
    difficulty: str | None = None
    attempts_used: int
    # AVAILABLE | UPCOMING | CLOSED | IN_PROGRESS | COMPLETED
    state: str
    active_attempt_id: int | None = None
    last_result: LastResultBrief | None = None


class AttemptOut(BaseModel):
    attempt_id: int
    assessment_id: int
    assessment_title: str
    status: AttemptStatus
    started_at: datetime
    expires_at: datetime
    server_time: datetime
    remaining_seconds: int
    questions: list[StudentQuestionOut]
    saved_answers: dict[str, int | str | None]
    fullscreen_exits: int = 0
    fullscreen_max_warnings: int = 2


class AttemptStatusOut(BaseModel):
    attempt_id: int
    status: AttemptStatus
    expires_at: datetime
    server_time: datetime
    remaining_seconds: int
    answered_count: int
    total_questions: int
    result_available: bool


class FullscreenExitIn(BaseModel):
    answers: list["AnswerIn"] = []


class FullscreenExitOut(BaseModel):
    attempt_id: int
    exits: int
    warnings_left: int
    auto_submitted: bool


class AnswerIn(BaseModel):
    """selected_option for multiple choice / true-false; text_answer for the written types."""
    question_id: int
    selected_option: int | None = Field(default=None, ge=0, le=3)
    text_answer: str | None = Field(default=None, max_length=20000)


class SubmitRequest(BaseModel):
    """Only answers are accepted. Any score/percentage fields sent by a client are ignored."""
    model_config = ConfigDict(extra="ignore")
    answers: list[AnswerIn] = Field(default_factory=list, max_length=200)


FullscreenExitIn.model_rebuild()
