from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Identity, Integer, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class Conversation(Base):
    """One conversation per pair of people; participant_one_id is always the lower user id."""
    __tablename__ = "conversations"
    __table_args__ = (
        CheckConstraint("participant_one_id < participant_two_id", name="ck_conversation_ordered_pair"),
        UniqueConstraint("participant_one_id", "participant_two_id", name="uq_conversation_pair"),
    )

    conversation_id: Mapped[int] = mapped_column(Integer, Identity(), primary_key=True)
    participant_one_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    participant_two_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True,
                                                    nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
