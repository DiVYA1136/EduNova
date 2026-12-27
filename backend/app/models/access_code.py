from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, String, text
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class AccountAccessCode(Base):
    """A six-digit code an admin issues to one admin or instructor account. Only an HMAC of the code is stored.

    gate_nonce belongs to the latest successful verification: the sign-in pass carries it, a successful password
    sign-in clears it (single use) and revoking or reissuing the code makes it unusable."""
    __tablename__ = "account_access_codes"
    __table_args__ = (
        CheckConstraint("status IN ('ACTIVE', 'REVOKED')", name="ck_access_code_status"),
        CheckConstraint("role IN ('ADMIN', 'INSTRUCTOR')", name="ck_access_code_role"),
        CheckConstraint("kind IN ('TEMPORARY', 'STANDARD')", name="ck_access_code_kind"),
        Index("uq_access_code_active_user", "user_id", unique=True, postgresql_where=text("status = 'ACTIVE'")),
        Index("uq_access_code_active_hash", "code_hash", unique=True, postgresql_where=text("status = 'ACTIVE'")),
        Index("ix_access_code_hash", "code_hash"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    role: Mapped[str] = mapped_column(String(12), nullable=False)
    kind: Mapped[str] = mapped_column(String(10), default="STANDARD", server_default="STANDARD", nullable=False)
    code_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[str] = mapped_column(String(10), default="ACTIVE", server_default="ACTIVE", nullable=False)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), index=True, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=text("now()"), nullable=False)
    last_used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    revoked_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), index=True, nullable=True)
    gate_nonce: Mapped[str | None] = mapped_column(String(64), nullable=True)
