from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, Integer, String, Text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base, TimestampMixin
from app.models.enums import Difficulty, QuestionSource, QuestionStatus, QuestionType, str_enum


QUESTION_SHAPE_CHECK = (
    "(question_type = 'MULTIPLE_CHOICE' AND jsonb_array_length(options) = 4 AND correct_option BETWEEN 0 AND 3)"
    " OR (question_type = 'TRUE_FALSE' AND jsonb_array_length(options) = 2 AND correct_option BETWEEN 0 AND 1)"
    " OR (question_type IN ('FILL_BLANK', 'SHORT_ANSWER') AND jsonb_array_length(accepted_answers) >= 1"
    " AND correct_option IS NULL)"
    " OR (question_type IN ('DESCRIPTIVE', 'CODING') AND correct_option IS NULL AND model_answer <> '')"
)


class Question(TimestampMixin, Base):
    __tablename__ = "questions"
    __table_args__ = (
        CheckConstraint(QUESTION_SHAPE_CHECK, name="ck_question_shape"),
        CheckConstraint("marks >= 1", name="ck_question_marks_positive"),
        Index("ix_questions_course_status", "course_id", "status"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    course_id: Mapped[int] = mapped_column(ForeignKey("courses.id", ondelete="CASCADE"), nullable=False)
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), index=True, nullable=True)
    text: Mapped[str] = mapped_column(Text, nullable=False)
    question_type: Mapped[QuestionType] = mapped_column(
        str_enum(QuestionType, "question_type"), default=QuestionType.MULTIPLE_CHOICE,
        server_default=QuestionType.MULTIPLE_CHOICE.value, index=True, nullable=False)
    options: Mapped[list[str]] = mapped_column(JSONB, default=list, server_default="[]", nullable=False)
    correct_option: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # Fill in the blank / short answer: answers accepted as correct (compared case- and space-insensitively).
    accepted_answers: Mapped[list[str]] = mapped_column(JSONB, default=list, server_default="[]", nullable=False)
    # Descriptive / coding: guidance for the marker (and the AI marking suggestion). Never shown to students.
    model_answer: Mapped[str] = mapped_column(Text, default="", server_default="", nullable=False)
    language: Mapped[str | None] = mapped_column(String(30), nullable=True)
    marks: Mapped[int] = mapped_column(Integer, default=1, server_default="1", nullable=False)
    explanation: Mapped[str] = mapped_column(Text, default="", server_default="", nullable=False)
    topic: Mapped[str] = mapped_column(String(120), index=True, nullable=False)
    difficulty: Mapped[Difficulty] = mapped_column(str_enum(Difficulty, "difficulty"), nullable=False)
    status: Mapped[QuestionStatus] = mapped_column(
        str_enum(QuestionStatus, "question_status"), default=QuestionStatus.DRAFT,
        server_default=QuestionStatus.DRAFT.value, nullable=False,
    )
    source: Mapped[QuestionSource] = mapped_column(str_enum(QuestionSource, "question_source"), nullable=False)
    reviewed_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), index=True, nullable=True)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    course = relationship("Course")
