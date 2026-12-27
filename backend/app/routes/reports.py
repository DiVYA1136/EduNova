"""GET /api/reports/{dataset}: one endpoint per dataset for the Reports page and its exports (same filters)."""
from datetime import date, datetime, timezone
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import get_current_user
from app.models import Course, Role, User
from app.services import report_service as rs
from app.services.audit_service import audit

router = APIRouter(prefix="/api/reports", tags=["reports"])

MEDIA = {"csv": "text/csv; charset=utf-8",
         "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
         "pdf": "application/pdf"}


def _course_ids(db: Session, user: User, course_id: int | None) -> list[int]:
    if user.role == Role.ADMIN:
        ids = list(db.scalars(select(Course.id)))
    elif user.role == Role.INSTRUCTOR:
        ids = list(db.scalars(select(Course.id).where(Course.instructor_id == user.id)))
    else:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Reports are available to instructors and admins")
    if course_id is not None:
        if course_id not in ids:
            raise HTTPException(status.HTTP_403_FORBIDDEN, "You can only report on your own courses")
        return [course_id]
    return ids


@router.get("/{dataset}")
def report(
    dataset: str,
    search: str = Query("", max_length=200),
    course_id: int | None = None,
    topic: str = Query("", max_length=120),
    difficulty: str = Query("", max_length=20),
    question_type: str = Query("", max_length=30),
    status_: str = Query("", alias="status", max_length=30),
    band: str = Query("", max_length=20),
    date_from: date | None = None,
    date_to: date | None = None,
    sort: str | None = Query(None, max_length=40),
    order: Literal["asc", "desc"] = "asc",
    offset: int = Query(0, ge=0),
    limit: int = Query(25, ge=1, le=200),
    format: Literal["json", "csv", "xlsx", "pdf"] = "json",
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if dataset not in rs.DATASETS:
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"Unknown report '{dataset}'")
    ds, _ = rs.DATASETS[dataset]
    if sort is not None and sort not in {c.key for c in ds.columns}:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, f"Cannot sort by '{sort}'")
    if difficulty.strip():
        try:
            rs.difficulty_label(difficulty)
        except ValueError:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Unknown difficulty") from None
    ids = _course_ids(db, user, course_id)
    f = rs.Filters(search=search, course_id=course_id, topic=topic, difficulty=difficulty,
                   question_type=question_type, status=status_, band=band, date_from=date_from, date_to=date_to)
    rows = rs.build(db, dataset, ids, f, sort, order)

    if format == "json":
        cols = [{"key": c.key, "label": c.label, "kind": c.kind} for c in ds.columns]
        page = [{k: rs._num(v) for k, v in r.items()} for r in rows[offset:offset + limit]]
        return {"dataset": dataset, "title": ds.title, "columns": cols, "rows": page, "total": len(rows),
                "offset": offset, "limit": limit}

    stamp = datetime.now(timezone.utc)
    if format == "csv":
        body = rs.to_csv(ds, rows)
    elif format == "xlsx":
        body = rs.to_xlsx(ds, rows)
    else:
        body = rs.to_pdf(ds, rows, f"{len(rows)} row(s) · generated {stamp:%Y-%m-%d %H:%M} UTC by {user.full_name}")
    audit(db, user, "report.export", "report", None, dataset=dataset, format=format, rows=len(rows))
    db.commit()
    name = f"{dataset}-report-{stamp:%Y%m%d-%H%M}.{format}"
    return Response(content=body, media_type=MEDIA[format],
                    headers={"Content-Disposition": f'attachment; filename="{name}"',
                             "X-Content-Type-Options": "nosniff", "Cache-Control": "no-store"})
