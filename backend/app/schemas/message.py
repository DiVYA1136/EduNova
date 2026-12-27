from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.models.enums import Role


class MessageIn(BaseModel):
    recipient_id: int
    body: str = Field(max_length=5000)

    @field_validator("body")
    @classmethod
    def _body(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("Message cannot be empty")
        return v


class Contact(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    full_name: str
    email: str
    role: Role


class MessageOut(BaseModel):
    id: int
    conversation_id: int | None = None
    sender_id: int
    recipient_id: int
    body: str
    created_at: datetime
    read_at: datetime | None
    mine: bool


class Conversation(BaseModel):
    user: Contact
    last_message: MessageOut
    unread: int
