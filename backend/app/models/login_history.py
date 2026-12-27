from datetime import datetime

from sqlalchemy import BigInteger, CheckConstraint, DateTime, ForeignKey, Identity, Index, String, func, text
from sqlalchemy.dialects.postgresql import INET
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class LoginHistory(Base):
    """Every sign-in attempt. The typed email and password are never stored."""
    __tablename__ = "login_history"
    __table_args__ = (
        CheckConstraint("login_status IN ('SUCCESS', 'FAILED', 'BLOCKED')", name="ck_login_status"),
        CheckConstraint("logout_time IS NULL OR logout_time >= login_time", name="ck_logout_after_login"),
        Index("ix_login_history_user_time", "user_id", text("login_time DESC")),
        Index("ix_login_history_time", "login_time"),
    )

    login_id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=True)
    login_time: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    logout_time: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    login_status: Mapped[str] = mapped_column(String(20), nullable=False)
    failure_reason: Mapped[str | None] = mapped_column(String(30), nullable=True)
    portal: Mapped[str | None] = mapped_column(String(20), nullable=True)
    ip_address: Mapped[str | None] = mapped_column(INET, nullable=True)
    user_agent: Mapped[str | None] = mapped_column(String(300), nullable=True)
