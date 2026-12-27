"""The signed-in user's own notifications (never anyone else's)."""
from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import get_current_user
from app.models import Notification, User
from app.schemas.notification import NotificationOut
from app.utils.pagination import Page, page_params, paginate

router = APIRouter(prefix="/api/notifications", tags=["notifications"])


@router.get("", response_model=list[NotificationOut])
def list_notifications(response: Response, unread_only: bool = False, page: Page = Depends(page_params),
                       user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    q = select(Notification).where(Notification.user_id == user.id).order_by(Notification.created_at.desc(),
                                                                            Notification.id.desc())
    if unread_only:
        q = q.where(~Notification.is_read)
    return paginate(db, q, page, response)


@router.get("/unread-count")
def unread_count(user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> dict:
    return {"unread": db.scalar(select(func.count()).select_from(Notification)
                                .where(Notification.user_id == user.id, ~Notification.is_read))}


@router.post("/read-all")
def read_all(user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> dict:
    res = db.execute(update(Notification).where(Notification.user_id == user.id, ~Notification.is_read)
                     .values(is_read=True))
    db.commit()
    return {"updated": res.rowcount}


@router.post("/{notification_id}/read", response_model=NotificationOut)
def mark_read(notification_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    n = db.get(Notification, notification_id)
    if n is None or n.user_id != user.id:  # someone else's notification looks the same as a missing one
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Notification not found")
    n.is_read = True
    db.commit()
    return n
