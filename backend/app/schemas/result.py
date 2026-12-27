from datetime import datetime

from pydantic import BaseModel

from app.models.enums import AttemptStatus


class TopicScore(BaseModel):
    topic: str
    correct: int
    total: int
    percentage: float          # share of the topic's marks earned
    marks: int | None = None   # absent in results graded before marks were recorded per topic
    max_marks: int | None = None


class ReviewItem(BaseModel):
    question_id: int
    position: int
    question_type: str = "MULTIPLE_CHOICE"
    text: str
    options: list[str]
    topic: str
    selected_option: int | None
    correct_option: int | None
    is_correct: bool
    explanation: str
    text_answer: str | None = None
    accepted_answers: list[str] = []
    model_answer: str = ""
    language: str | None = None
    awarded_marks: int | None = None
    max_marks: int = 1
    review_status: str | None = None
    feedback: str = ""


class ResultOut(BaseModel):
    fullscreen_exits: int = 0
    auto_submitted_reason: str | None = None
    attempt_id: int
    assessment_id: int
    assessment_title: str
    course_id: int
    course_title: str
    status: AttemptStatus
    started_at: datetime
    submitted_at: datetime | None
    total_questions: int
    correct_count: int
    incorrect_count: int
    unanswered_count: int
    score: int
    max_score: int
    percentage: float
    passed: bool
    is_final: bool = True
    pending_reviews: int = 0
    passing_percentage: float
    topic_breakdown: list[TopicScore]
    graded_at: datetime
    answers_released: bool
    review: list[ReviewItem] | None = None
    # submission flags (only meaningful on the submit response)
    already_finalized: bool = False
    late_answers_ignored: bool = False


class ResultBrief(BaseModel):
    attempt_id: int
    assessment_id: int
    assessment_title: str
    course_id: int
    course_title: str
    status: AttemptStatus
    percentage: float
    passed: bool
    is_final: bool = True
    score: int
    max_score: int
    graded_at: datetime


class SubmissionRow(BaseModel):
    fullscreen_exits: int = 0
    auto_submitted_reason: str | None = None
    attempt_id: int
    student_id: int
    student_name: str
    student_email: str
    status: AttemptStatus
    started_at: datetime
    submitted_at: datetime | None
    percentage: float | None
    score: int | None
    max_score: int | None
    passed: bool | None
