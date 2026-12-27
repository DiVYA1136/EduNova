"""Roles and permissions as data. The backend's route guards remain the enforcement point; these tables document
them, and a test keeps both in step (see app/permissions.py)."""
from sqlalchemy import Column, ForeignKey, String, Table, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class RoleRecord(Base):
    __tablename__ = "roles"

    code: Mapped[str] = mapped_column(String(20), primary_key=True)
    name: Mapped[str] = mapped_column(String(60), nullable=False)
    description: Mapped[str] = mapped_column(Text, default="", server_default="", nullable=False)


class Permission(Base):
    __tablename__ = "permissions"

    code: Mapped[str] = mapped_column(String(60), primary_key=True)
    description: Mapped[str] = mapped_column(Text, default="", server_default="", nullable=False)


role_permissions = Table(
    "role_permissions", Base.metadata,
    Column("role_code", String(20), ForeignKey("roles.code", ondelete="CASCADE", onupdate="CASCADE"), primary_key=True),
    Column("permission_code", String(60), ForeignKey("permissions.code", ondelete="CASCADE", onupdate="CASCADE"),
           primary_key=True),
)
