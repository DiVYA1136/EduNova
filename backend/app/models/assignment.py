from datetime import datetime

from sqlalchemy import BigInteger, Boolean, DateTime, ForeignKey, Integer, Numeric, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base, TimestampMixin
from app.models.enums import SubmissionStatus, str_enum


class Assignment(TimestampMixin, Base):
    __tablename__ = "assignments"

    id: Mapped[int] = mapped_column(primary_key=True)
    course_id: Mapped[int] = mapped_column(ForeignKey("courses.id", ondelete="CASCADE"), index=True, nullable=False)
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), index=True, nullable=True)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str] = mapped_column(Text, default="", server_default="", nullable=False)
    instructions: Mapped[str] = mapped_column(Text, default="", server_default="", nullable=False)
    due_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True, nullable=False)
    max_marks: Mapped[int] = mapped_column(Integer, nullable=False)
    allow_late: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false", nullable=False)
    is_published: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true", nullable=False)

    course = relationship("Course")
    attachments = relationship("AssignmentAttachment", back_populates="assignment", cascade="all, delete-orphan",
                               order_by="AssignmentAttachment.position, AssignmentAttachment.id")
    submissions = relationship("AssignmentSubmission", back_populates="assignment", passive_deletes=True)


class AssignmentSubmission(TimestampMixin, Base):
    __tablename__ = "assignment_submissions"
    __table_args__ = (UniqueConstraint("assignment_id", "student_id", name="uq_submission_assignment_student"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    # RESTRICT: an assignment with submissions cannot be deleted (academic history is kept)
    assignment_id: Mapped[int] = mapped_column(ForeignKey("assignments.id", ondelete="RESTRICT"),
                                               nullable=False)
    student_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    text_answer: Mapped[str] = mapped_column(Text, default="", server_default="", nullable=False)
    file_key: Mapped[str | None] = mapped_column(String(500), unique=True, nullable=True)
    file_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    file_type: Mapped[str | None] = mapped_column(String(120), nullable=True)
    file_size: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    submitted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    is_late: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false", nullable=False)
    status: Mapped[SubmissionStatus] = mapped_column(str_enum(SubmissionStatus, "submission_status"), index=True,
                                                     default=SubmissionStatus.SUBMITTED, nullable=False)
    marks: Mapped[float | None] = mapped_column(Numeric(7, 2), nullable=True)
    feedback: Mapped[str] = mapped_column(Text, default="", server_default="", nullable=False)
    graded_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), index=True, nullable=True)
    graded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    assignment = relationship("Assignment", back_populates="submissions")
    student = relationship("User", foreign_keys=[student_id])
