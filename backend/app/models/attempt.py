from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Index, Integer, String, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base, TimestampMixin
from app.models.enums import AttemptStatus, str_enum


class AssessmentAttempt(TimestampMixin, Base):
    __tablename__ = "assessment_attempts"
    __table_args__ = (
        # At most one in-progress attempt per student per assessment (blocks double "start" races).
        Index(
            "uq_attempt_one_in_progress", "student_id", "assessment_id", unique=True,
            postgresql_where=text("status = 'IN_PROGRESS'"),
        ),
        Index("ix_attempts_student_assessment", "student_id", "assessment_id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    assessment_id: Mapped[int] = mapped_column(ForeignKey("assessments.id", ondelete="CASCADE"), index=True, nullable=False)
    student_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    status: Mapped[AttemptStatus] = mapped_column(
        str_enum(AttemptStatus, "attempt_status"), default=AttemptStatus.IN_PROGRESS,
        server_default=AttemptStatus.IN_PROGRESS.value, index=True, nullable=False,
    )

    # full-screen rule: each exit is recorded; exceeding FULLSCREEN_MAX_WARNINGS submits the attempt
    fullscreen_exits: Mapped[int] = mapped_column(Integer, default=0, server_default="0", nullable=False)
    last_fullscreen_exit_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    auto_submitted_reason: Mapped[str | None] = mapped_column(String(40), nullable=True)

    assessment = relationship("Assessment")
    student = relationship("User")
    answers = relationship("Answer", back_populates="attempt", cascade="all, delete-orphan")
    result = relationship("Result", back_populates="attempt", uselist=False)
