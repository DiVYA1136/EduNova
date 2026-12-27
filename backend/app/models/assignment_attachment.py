from datetime import datetime

from sqlalchemy import BigInteger, CheckConstraint, DateTime, ForeignKey, Integer, String, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


class AssignmentAttachment(Base):
    """A file (document, image, ZIP, video) or a web link attached to an assignment by its instructor."""
    __tablename__ = "assignment_attachments"
    __table_args__ = (
        CheckConstraint("kind IN ('FILE', 'LINK')", name="ck_assignment_attachment_kind"),
        CheckConstraint("(kind = 'FILE' AND storage_key IS NOT NULL AND url IS NULL) OR "
                        "(kind = 'LINK' AND url IS NOT NULL AND storage_key IS NULL)",
                        name="ck_assignment_attachment_shape"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    assignment_id: Mapped[int] = mapped_column(ForeignKey("assignments.id", ondelete="CASCADE"), index=True,
                                               nullable=False)
    kind: Mapped[str] = mapped_column(String(4), nullable=False)
    storage_key: Mapped[str | None] = mapped_column(String(500), unique=True, nullable=True)
    file_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    content_type: Mapped[str | None] = mapped_column(String(120), nullable=True)
    size: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    url: Mapped[str | None] = mapped_column(String(2000), nullable=True)
    title: Mapped[str] = mapped_column(String(200), default="", server_default="", nullable=False)
    position: Mapped[int] = mapped_column(Integer, default=0, server_default="0", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    assignment = relationship("Assignment", back_populates="attachments")
