"""Create in-app notifications. Each call adds one row per recipient (no commit: the caller's transaction)."""
from collections.abc import Iterable

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Notification, Role, User


def notify(db: Session, user_ids: Iterable[int | None], type_: str, title: str, body: str = "", link: str = "") -> None:
    for uid in {u for u in user_ids if u}:
        db.add(Notification(user_id=uid, type=type_, title=title[:200], body=body, link=link[:300]))


def notify_admins(db: Session, type_: str, title: str, body: str = "", link: str = "") -> None:
    ids = db.scalars(select(User.id).where(User.role == Role.ADMIN, User.is_active)).all()
    notify(db, ids, type_, title, body, link)
