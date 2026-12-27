from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Index, Text, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base, TimestampMixin
from app.models.enums import EnrollmentStatus, str_enum


class EnrollmentRequest(TimestampMixin, Base):
    """A student's request to join a course. Approval creates the Enrollment (access) row."""
    __tablename__ = "enrollment_requests"
    __table_args__ = (
        # at most one open request per student and course
        Index("uq_enrollment_request_pending", "student_id", "course_id", unique=True,
              postgresql_where=text("status = 'PENDING'")),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    student_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    course_id: Mapped[int] = mapped_column(ForeignKey("courses.id", ondelete="CASCADE"), index=True, nullable=False)
    status: Mapped[EnrollmentStatus] = mapped_column(str_enum(EnrollmentStatus, "enrollment_status"), index=True,
                                                     default=EnrollmentStatus.PENDING, nullable=False)
    message: Mapped[str] = mapped_column(Text, default="", server_default="", nullable=False)
    decision_note: Mapped[str] = mapped_column(Text, default="", server_default="", nullable=False)
    decided_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), index=True, nullable=True)
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    student = relationship("User", foreign_keys=[student_id])
    course = relationship("Course")
