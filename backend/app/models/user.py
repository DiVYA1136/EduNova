from datetime import datetime

from sqlalchemy import Boolean, DateTime, Enum, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base, TimestampMixin
from app.models.enums import Role


class User(TimestampMixin, Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True, nullable=False)
    full_name: Mapped[str] = mapped_column(String(120), nullable=False)
    # Kept equal to full_name by the trg_users_sync_names trigger; set all three via user_service.set_names().
    first_name: Mapped[str] = mapped_column(String(120), default="", server_default="", nullable=False)
    last_name: Mapped[str] = mapped_column(String(120), default="", server_default="", nullable=False)
    hashed_password: Mapped[str] = mapped_column(String(255), nullable=False)
    # Allowed values live in the roles table (FK), so no CHECK constraint here.
    role: Mapped[Role] = mapped_column(
        Enum(Role, name="user_role", native_enum=False, create_constraint=False, length=20,
             values_callable=lambda e: [m.value for m in e], validate_strings=True),
        ForeignKey("roles.code", name="fk_users_role", onupdate="CASCADE", ondelete="RESTRICT"),
        index=True, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true", nullable=False)
    # Institution ID / roll number (staff or student number). Stored upper-cased so uniqueness ignores case.
    # Not called "student_id": that name already means a users.id foreign key elsewhere.
    id_number: Mapped[str | None] = mapped_column(String(30), unique=True, nullable=True)
    # Set when an admin gives the account a temporary password; cleared when the user picks their own.
    must_change_password: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false",
                                                       nullable=False)
    # Last time the password changed. Tokens issued before it are refused, so a password change, reset or
    # admin-issued temporary password ends every older session.
    password_changed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    taught_courses = relationship("Course", back_populates="instructor", foreign_keys="Course.instructor_id")
    enrollments = relationship("Enrollment", back_populates="student", cascade="all, delete-orphan")
