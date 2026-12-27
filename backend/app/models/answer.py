from datetime import datetime

from sqlalchemy import Boolean, CheckConstraint, DateTime, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base, TimestampMixin


class Answer(TimestampMixin, Base):
    __tablename__ = "answers"
    __table_args__ = (
        UniqueConstraint("attempt_id", "question_id", name="uq_answer_attempt_question"),
        CheckConstraint("selected_option IS NULL OR selected_option BETWEEN 0 AND 3", name="ck_answer_option_range"),
        CheckConstraint("review_status IS NULL OR review_status IN ('AUTO', 'PENDING', 'REVIEWED')",
                        name="ck_answer_review_status"),
        CheckConstraint("(awarded_marks IS NULL OR awarded_marks >= 0) AND "
                        "(ai_suggested_marks IS NULL OR ai_suggested_marks >= 0)", name="ck_answer_marks_not_negative"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    attempt_id: Mapped[int] = mapped_column(
        ForeignKey("assessment_attempts.id", ondelete="CASCADE"), nullable=False
    )
    question_id: Mapped[int] = mapped_column(ForeignKey("questions.id", ondelete="RESTRICT"), index=True, nullable=False)
    selected_option: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # Set by the grading service only; never accepted from the client.
    is_correct: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    # Fill in the blank, short answer, descriptive and coding answers.
    text_answer: Mapped[str | None] = mapped_column(Text, nullable=True)
    # Marks given (by the grading service, or by the instructor for descriptive / coding answers).
    awarded_marks: Mapped[int | None] = mapped_column(Integer, nullable=True)
    ai_suggested_marks: Mapped[int | None] = mapped_column(Integer, nullable=True)
    ai_feedback: Mapped[str] = mapped_column(Text, default="", server_default="", nullable=False)
    feedback: Mapped[str] = mapped_column(Text, default="", server_default="", nullable=False)
    # AUTO = marked automatically; PENDING = waiting for the instructor; REVIEWED = marked by the instructor.
    review_status: Mapped[str | None] = mapped_column(String(10), index=True, nullable=True)
    reviewed_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), index=True, nullable=True)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    attempt = relationship("AssessmentAttempt", back_populates="answers")
    question = relationship("Question")
