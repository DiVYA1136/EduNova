from datetime import datetime
from urllib.parse import urlparse

from pydantic import BaseModel, ConfigDict, Field, field_validator


def _video(v: str | None) -> str | None:
    if v in (None, ""):
        return v
    v = v.strip()
    p = urlparse(v)
    if p.scheme not in ("http", "https") or not p.netloc or " " in v:
        raise ValueError("Video link must be a full http(s) URL, e.g. https://www.youtube.com/watch?v=...")
    return v


class ModuleIn(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    description: str = Field(default="", max_length=5000)
    position: int = Field(default=0, ge=0, le=10000)


class ModuleUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=5000)
    position: int | None = Field(default=None, ge=0, le=10000)


class LessonIn(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    content: str = Field(default="", max_length=50000)
    video_url: str = Field(default="", max_length=500)
    material_id: int | None = None
    position: int = Field(default=0, ge=0, le=10000)
    _v = field_validator("video_url")(classmethod(lambda cls, v: _video(v)))


class LessonUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=200)
    content: str | None = Field(default=None, max_length=50000)
    video_url: str | None = Field(default=None, max_length=500)
    material_id: int | None = None
    position: int | None = Field(default=None, ge=0, le=10000)
    _v = field_validator("video_url")(classmethod(lambda cls, v: _video(v)))


class MaterialBrief(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    title: str
    original_filename: str


class LessonOut(BaseModel):
    id: int
    module_id: int
    title: str
    content: str
    video_url: str
    material: MaterialBrief | None
    position: int
    completed: bool = False


class ModuleOut(BaseModel):
    id: int
    course_id: int
    title: str
    description: str
    position: int
    lessons: list[LessonOut]
    completed: bool = False


class CourseProgress(BaseModel):
    course_id: int
    course_code: str
    course_title: str
    lessons_total: int
    lessons_completed: int
    modules_total: int
    modules_completed: int
    assignments_total: int = 0
    assignments_submitted: int = 0
    assessments_total: int = 0
    assessments_attempted: int = 0
    completion_percentage: float
    last_activity: datetime | None = None


class StudentProgressRow(BaseModel):
    student_id: int
    student_name: str
    student_email: str
    lessons_total: int
    lessons_completed: int
    completion_percentage: float
