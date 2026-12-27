"""Direct messages between allowed pairs (see message_service). Clients poll for new messages."""
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import and_, func, or_, select, update
from sqlalchemy.orm import Session

from app.config import settings
from app.database import get_db
from app.dependencies import get_current_user
from app.models import Message, User
from app.schemas.message import Contact, Conversation, MessageIn, MessageOut
from app.services import message_service
from app.utils.helpers import db_now
from app.utils.rate_limit import limiter

router = APIRouter(prefix="/api/messages", tags=["messages"])


def _out(m: Message, me: User) -> MessageOut:
    return MessageOut(id=m.id, conversation_id=m.conversation_id, sender_id=m.sender_id, recipient_id=m.recipient_id, body=m.body,
                      created_at=m.created_at, read_at=m.read_at, mine=m.sender_id == me.id)


def _pair(a: int, b: int):
    return or_(and_(Message.sender_id == a, Message.recipient_id == b),
               and_(Message.sender_id == b, Message.recipient_id == a))


@router.get("/contacts", response_model=list[Contact])
def contacts(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return message_service.contacts(db, user)


@router.get("/unread-count")
def unread_count(user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> dict:
    return {"unread": db.scalar(select(func.count()).select_from(Message)
                                .where(Message.recipient_id == user.id, Message.read_at.is_(None)))}


@router.get("/conversations", response_model=list[Conversation])
def conversations(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    partner = func.coalesce(
        func.nullif(Message.sender_id, user.id), Message.recipient_id).label("partner")
    last_ids = (select(func.max(Message.id)).where(or_(Message.sender_id == user.id, Message.recipient_id == user.id))
                .group_by(partner))
    lasts = db.scalars(select(Message).where(Message.id.in_(last_ids)).order_by(Message.id.desc())).all()
    unread = dict(db.execute(select(Message.sender_id, func.count()).where(
        Message.recipient_id == user.id, Message.read_at.is_(None)).group_by(Message.sender_id)).all())
    out = []
    for m in lasts:
        other_id = m.recipient_id if m.sender_id == user.id else m.sender_id
        other = db.get(User, other_id)
        out.append(Conversation(user=Contact.model_validate(other), last_message=_out(m, user),
                                unread=unread.get(other_id, 0)))
    return out


@router.get("/with/{user_id}", response_model=list[MessageOut])
def thread(user_id: int, after_id: int = Query(0, ge=0), limit: int = Query(200, ge=1, le=500),
           user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """The conversation with one person, oldest first. Opening it marks their messages as read."""
    other = db.get(User, user_id)
    if other is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "User not found")
    has_history = db.scalar(select(Message.id).where(_pair(user.id, other.id)).limit(1)) is not None
    if not has_history and not message_service.can_message(db, user, other):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "You cannot message this person")
    rows = db.scalars(select(Message).where(_pair(user.id, other.id), Message.id > after_id)
                      .order_by(Message.id).limit(limit)).all()
    if any(m.recipient_id == user.id and m.read_at is None for m in rows):
        db.execute(update(Message).where(Message.sender_id == other.id, Message.recipient_id == user.id,
                                         Message.read_at.is_(None)).values(read_at=db_now(db)))
        db.commit()
    return [_out(m, user) for m in rows]


@router.post("", response_model=MessageOut, status_code=status.HTTP_201_CREATED)
def send(data: MessageIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if data.recipient_id == user.id:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "You cannot message yourself")
    other = db.get(User, data.recipient_id)
    if other is None or not other.is_active:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Recipient not found")
    if not message_service.can_message(db, user, other):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "You cannot message this person")
    key = f"msg:{user.id}"
    limiter.check(key, settings.MESSAGES_PER_MINUTE, 60, "You are sending messages too quickly. Please wait a moment.")
    limiter.hit(key)
    m = Message(sender_id=user.id, recipient_id=other.id, body=data.body,
                conversation_id=message_service.conversation_id_for(db, user.id, other.id))
    db.add(m)
    db.commit()
    db.refresh(m)
    return _out(m, user)
