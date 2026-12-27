"""limit/offset pagination. List bodies stay plain arrays; the total goes in the X-Total-Count header."""
from dataclasses import dataclass

from fastapi import Query, Response
from sqlalchemy import Select, func, select
from sqlalchemy.orm import Session


@dataclass
class Page:
    limit: int
    offset: int


def page_params(limit: int = Query(50, ge=1, le=200), offset: int = Query(0, ge=0)) -> Page:
    return Page(limit, offset)


def paginate(db: Session, query: Select, page: Page, response: Response) -> list:
    total = db.scalar(select(func.count()).select_from(query.order_by(None).subquery()))
    response.headers["X-Total-Count"] = str(total)
    return list(db.scalars(query.limit(page.limit).offset(page.offset)))
