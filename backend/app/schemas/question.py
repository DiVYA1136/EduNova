"""Question schemas. QuestionOut is staff-only (contains the answer key).
Student-facing question schemas live in schemas/assessment.py and deliberately have no answer fields."""
from datetime import datetime

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.models.enums import CODING_LANGUAGES, Difficulty, QuestionSource, QuestionStatus, QuestionType


def _check_options(v: list[str] | None, n: int = 4) -> list[str] | None:
    if v is None:
        return v
    v = [str(o).strip() for o in v]
    if any(not o for o in v):
        raise ValueError("options must not be empty")
    if any(len(o) > 500 for o in v):
        raise ValueError("options must be at most 500 characters")
    if len({o.lower() for o in v}) != n:
        raise ValueError("options must be distinct")
    return v


TF_OPTIONS = ["True", "False"]


def normalize_question(d: dict) -> dict:
    """Validate and normalise the type-dependent fields of a question (mutates and returns d).
    Raises ValueError with a message suitable for a 422 response."""
    qtype = QuestionType(d.get("question_type") or QuestionType.MULTIPLE_CHOICE)
    d["question_type"] = qtype
    t = qtype.value
    if t == "MULTIPLE_CHOICE":
        opts = d.get("options") or []
        if len(opts) != 4:
            raise ValueError("A multiple-choice question needs exactly 4 options")
        d["options"] = _check_options(opts)
        if not isinstance(d.get("correct_option"), int) or not 0 <= d["correct_option"] <= 3:
            raise ValueError("Choose which of the 4 options is correct (correct_option 0-3)")
        d["accepted_answers"], d["model_answer"], d["language"] = [], d.get("model_answer") or "", None
    elif t == "TRUE_FALSE":
        d["options"] = list(TF_OPTIONS)
        if d.get("correct_option") not in (0, 1) or isinstance(d.get("correct_option"), bool):
            raise ValueError("A true/false question needs correct_option 0 (True) or 1 (False)")
        d["accepted_answers"], d["language"] = [], None
    elif t in ("FILL_BLANK", "SHORT_ANSWER"):
        answers = [str(a).strip() for a in (d.get("accepted_answers") or []) if str(a).strip()]
        if not answers:
            raise ValueError("Give at least one accepted answer")
        if len(answers) > 10 or any(len(a) > 200 for a in answers):
            raise ValueError("Up to 10 accepted answers of at most 200 characters")
        d.update(options=[], correct_option=None, accepted_answers=list(dict.fromkeys(answers)), language=None)
    else:  # DESCRIPTIVE, CODING
        model = (d.get("model_answer") or "").strip()
        if not model:
            raise ValueError("Give a model answer (used to mark the student's answer)")
        d.update(options=[], correct_option=None, accepted_answers=[], model_answer=model)
        if t == "CODING":
            lang = (d.get("language") or "").strip().lower()
            if lang not in CODING_LANGUAGES:
                raise ValueError(f"Choose a programming language: {', '.join(CODING_LANGUAGES)}")
            d["language"] = lang
        else:
            d["language"] = None
    return d


class QuestionBase(BaseModel):
    question_type: QuestionType = QuestionType.MULTIPLE_CHOICE
    text: str = Field(min_length=5, max_length=2000)
    options: list[str] = Field(default_factory=list, max_length=4)
    correct_option: int | None = Field(default=None, ge=0, le=3)
    accepted_answers: list[str] = Field(default_factory=list, max_length=10)
    model_answer: str = Field(default="", max_length=10000)
    language: str | None = Field(default=None, max_length=30)
    explanation: str = Field(default="", max_length=3000)
    topic: str = Field(min_length=1, max_length=120)
    difficulty: Difficulty
    marks: int = Field(default=1, ge=1, le=100)

    @model_validator(mode="after")
    def _shape(self):
        fixed = normalize_question(self.model_dump())
        for k in ("question_type", "options", "correct_option", "accepted_answers", "model_answer", "language"):
            object.__setattr__(self, k, fixed[k])
        return self


class QuestionCreate(QuestionBase):
    course_id: int


class NewQuestionIn(QuestionBase):
    """A question written or generated inside the assessment builder, saved together with the assessment.
    source only labels where it came from (Gemini, offline fallback or typed by the instructor)."""
    source: Literal["AI", "FALLBACK", "MANUAL"] = "MANUAL"


class GeneratedPreview(QuestionBase):
    """A generated question that has not been saved yet (assessment builder preview)."""
    source: Literal["AI", "FALLBACK"]


class QuestionUpdate(BaseModel):
    """Partial edit; the merged result is re-validated with normalize_question (the type cannot change)."""
    text: str | None = Field(default=None, min_length=5, max_length=2000)
    options: list[str] | None = Field(default=None, max_length=4)
    correct_option: int | None = Field(default=None, ge=0, le=3)
    accepted_answers: list[str] | None = Field(default=None, max_length=10)
    model_answer: str | None = Field(default=None, max_length=10000)
    language: str | None = Field(default=None, max_length=30)
    explanation: str | None = Field(default=None, max_length=3000)
    topic: str | None = Field(default=None, min_length=1, max_length=120)
    difficulty: Difficulty | None = None
    marks: int | None = Field(default=None, ge=1, le=100)


class QuestionOut(QuestionBase):
    model_config = ConfigDict(from_attributes=True)

    id: int
    course_id: int
    status: QuestionStatus
    source: QuestionSource
    reviewed_at: datetime | None
    created_at: datetime
    in_published_assessment: bool = False
    duplicate_of: int | None = None  # id of the earliest live question with the same wording


class GenerateRequest(BaseModel):
    course_id: int
    topic: str = Field(min_length=2, max_length=120)
    difficulty: Difficulty
    count: int = Field(ge=1, le=20)
    question_type: QuestionType = QuestionType.MULTIPLE_CHOICE
    # Content the questions must be based on: course materials (their text is extracted) and/or one public URL.
    material_ids: list[int] = Field(default_factory=list, max_length=10)
    source_url: str | None = Field(default=None, max_length=500)
    # False: return previews for the assessment builder without saving them.
    save: bool = True

    @field_validator("topic")
    @classmethod
    def _strip(cls, v: str) -> str:
        return v.strip()


class GenerateResponse(BaseModel):
    duplicates_skipped: int = 0
    source: str
    dropped: int
    notice: str
    questions: list[QuestionOut] = []
    previews: list[GeneratedPreview] = []
