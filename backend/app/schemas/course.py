from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.models.enums import Difficulty, EnrollmentStatus


class InstructorBrief(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    full_name: str
    email: str


class CourseBase(BaseModel):
    title: str = Field(min_length=2, max_length=200)
    description: str = Field(default="", max_length=5000)
    category: str = Field(default="", max_length=60)
    objectives: str = Field(default="", max_length=5000)
    duration_weeks: int | None = Field(default=None, ge=1, le=520)
    difficulty: Difficulty | None = None

    @field_validator("category")
    @classmethod
    def _strip_category(cls, v: str) -> str:
        return v.strip()


class CourseCreate(CourseBase):
    code: str = Field(min_length=2, max_length=20, pattern=r"^[A-Za-z0-9_-]+$")
    instructor_id: int | None = None
    is_published: bool = True

    @field_validator("code")
    @classmethod
    def _upper(cls, v: str) -> str:
        return v.upper()


class CourseUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=2, max_length=200)
    description: str | None = Field(default=None, max_length=5000)
    category: str | None = Field(default=None, max_length=60)
    objectives: str | None = Field(default=None, max_length=5000)
    duration_weeks: int | None = Field(default=None, ge=1, le=520)
    difficulty: Difficulty | None = None
    is_published: bool | None = None
    is_active: bool | None = None


    @field_validator("category")
    @classmethod
    def _strip_category(cls, v: str | None) -> str | None:
        return v.strip() if v is not None else v


class AssignInstructor(BaseModel):
    instructor_id: int | None


class CourseOut(CourseBase):
    model_config = ConfigDict(from_attributes=True)
    id: int
    code: str
    is_active: bool
    is_published: bool
    instructor: InstructorBrief | None = None
    student_count: int = 0
    material_count: int = 0
    assessment_count: int = 0
    created_at: datetime


class EnrollRequest(BaseModel):
    student_ids: list[int] = Field(min_length=1, max_length=500)


class EnrolledStudent(BaseModel):
    id: int
    full_name: str
    email: str
    enrolled_at: datetime


class CatalogCourse(CourseOut):
    """A published course as students browse it, with the caller's own enrollment status (if any)."""
    enrollment_status: EnrollmentStatus | None = None
