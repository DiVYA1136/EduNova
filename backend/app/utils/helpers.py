from datetime import datetime, timezone

from sqlalchemy import func, select
from sqlalchemy.orm import Session


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def db_now(db: Session) -> datetime:
    """Current time according to PostgreSQL — the single clock for timers and availability windows."""
    return db.execute(select(func.now())).scalar_one()


def round2(value) -> float:
    return round(float(value or 0), 2)


def keyword_match(text: str, key: str) -> bool:
    """Word-aware keyword test used for topic matching.

    Multi-word keys match as phrases. Single-word keys match a word that starts with the key and is at most
    five letters longer (so 'sort' matches 'sorting', 'normaliz' matches 'normalization', but 'java' does
    not match 'javascript').
    """
    import re

    t = text.lower()
    k = key.lower()
    if " " in k or "-" in k:
        return k in t
    return any(w.startswith(k) and len(w) - len(k) <= 5 for w in re.findall(r"[a-z0-9]+", t))
