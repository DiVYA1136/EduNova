"""Role-specific profile details, one table per role schema. The primary key IS the user's users.id, so
admin_id / instructor_id / student_id match every other table's references to that person."""
from datetime import date, datetime

from sqlalchemy import CheckConstraint, Date, DateTime, ForeignKey, SmallInteger, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class _ProfileBase:
    phone_number: Mapped[str | None] = mapped_column(String(30), nullable=True)
    profile_image: Mapped[str | None] = mapped_column(String(500), unique=True, nullable=True)  # storage key
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(),
                                                 onupdate=func.now(), nullable=False)


class AdminProfile(_ProfileBase, Base):
    __tablename__ = "profile_details"
    __table_args__ = {"schema": "admin"}

    admin_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    designation: Mapped[str | None] = mapped_column(String(120), nullable=True)
    department: Mapped[str | None] = mapped_column(String(120), nullable=True)


class InstructorProfile(_ProfileBase, Base):
    __tablename__ = "profile_details"
    __table_args__ = (
        CheckConstraint("experience_years IS NULL OR experience_years BETWEEN 0 AND 60",
                        name="ck_instructor_experience_range"),
        {"schema": "instructor"},
    )

    instructor_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    qualification: Mapped[str | None] = mapped_column(String(200), nullable=True)
    specialization: Mapped[str | None] = mapped_column(String(200), nullable=True)
    experience_years: Mapped[int | None] = mapped_column(SmallInteger, nullable=True)
    designation: Mapped[str | None] = mapped_column(String(120), nullable=True)
    department: Mapped[str | None] = mapped_column(String(120), nullable=True)
    bio: Mapped[str] = mapped_column(Text, default="", server_default="", nullable=False)
    joining_date: Mapped[date | None] = mapped_column(Date, nullable=True)


class StudentProfile(_ProfileBase, Base):
    __tablename__ = "profile_details"
    __table_args__ = (
        CheckConstraint("date_of_birth IS NULL OR date_of_birth <= CURRENT_DATE", name="ck_student_dob_not_future"),
        {"schema": "student"},
    )

    student_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    registration_number: Mapped[str | None] = mapped_column(String(30), unique=True, nullable=True)
    date_of_birth: Mapped[date | None] = mapped_column(Date, nullable=True)
    gender: Mapped[str | None] = mapped_column(String(20), nullable=True)
    address: Mapped[str] = mapped_column(Text, default="", server_default="", nullable=False)
    qualification: Mapped[str | None] = mapped_column(String(200), nullable=True)
    department: Mapped[str | None] = mapped_column(String(120), nullable=True)
    academic_year: Mapped[str | None] = mapped_column(String(20), nullable=True)
    registration_date: Mapped[date | None] = mapped_column(Date, nullable=True)
