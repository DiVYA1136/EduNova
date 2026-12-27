from datetime import datetime

from sqlalchemy import (
    Boolean, CheckConstraint, DateTime, ForeignKey, Integer, Numeric, String, Text, UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base, TimestampMixin
from app.models.enums import AnswerRelease, str_enum


class Assessment(TimestampMixin, Base):
    __tablename__ = "assessments"
    __table_args__ = (
        CheckConstraint("duration_minutes BETWEEN 1 AND 300", name="ck_assessment_duration"),
        CheckConstraint("passing_percentage BETWEEN 0 AND 100", name="ck_assessment_passing"),
        CheckConstraint("max_attempts >= 1", name="ck_assessment_max_attempts"),
        CheckConstraint("difficulty IS NULL OR difficulty IN ('EASY', 'MEDIUM', 'HARD', 'MIXED')",
                        name="ck_assessment_difficulty"),
        CheckConstraint(
            "available_until IS NULL OR available_from IS NULL OR available_until > available_from",
            name="ck_assessment_window",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    course_id: Mapped[int] = mapped_column(ForeignKey("courses.id", ondelete="CASCADE"), index=True, nullable=False)
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), index=True, nullable=True)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str] = mapped_column(Text, default="", server_default="", nullable=False)
    duration_minutes: Mapped[int] = mapped_column(Integer, nullable=False)
    passing_percentage: Mapped[float] = mapped_column(Numeric(5, 2), nullable=False)
    available_from: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    available_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    is_published: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false", nullable=False)
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    show_answers_after: Mapped[AnswerRelease] = mapped_column(
        str_enum(AnswerRelease, "answer_release"), default=AnswerRelease.IMMEDIATELY,
        server_default=AnswerRelease.IMMEDIATELY.value, nullable=False,
    )
    max_attempts: Mapped[int] = mapped_column(Integer, default=1, server_default="1", nullable=False)
    # Optional overall level shown to students: EASY / MEDIUM / HARD (Basic / Intermediate / Hard) or MIXED.
    difficulty: Mapped[str | None] = mapped_column(String(10), nullable=True)

    course = relationship("Course")
    question_links = relationship(
        "AssessmentQuestion", back_populates="assessment", cascade="all, delete-orphan",
        order_by="AssessmentQuestion.position",
    )

    @property
    def total_questions(self) -> int:
        return len(self.question_links)


class AssessmentQuestion(Base):
    """Ordered association between an assessment and a question from its course."""
    __tablename__ = "assessment_questions"
    __table_args__ = (UniqueConstraint("assessment_id", "position", name="uq_assessment_question_position"),)

    assessment_id: Mapped[int] = mapped_column(
        ForeignKey("assessments.id", ondelete="CASCADE"), primary_key=True
    )
    question_id: Mapped[int] = mapped_column(
        ForeignKey("questions.id", ondelete="RESTRICT"), primary_key=True, index=True
    )
    position: Mapped[int] = mapped_column(Integer, nullable=False)
    marks: Mapped[int] = mapped_column(Integer, default=1, server_default="1", nullable=False)

    assessment = relationship("Assessment", back_populates="question_links")
    question = relationship("Question")
