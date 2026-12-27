"""FastAPI application entry point."""
import logging

from fastapi import Depends, FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.exc import DataError
from sqlalchemy.orm import Session

from app.config import settings
from app.database import get_db
logging.basicConfig(level=settings.LOG_LEVEL.upper(), format="%(asctime)s %(levelname)s %(name)s: %(message)s")

from app.routes import (
    admin, auth, courses, materials, questions, assessments, submissions, analytics, student, instructor, enrollments,
    notifications, content, progress, assignments, messages, practice, profiles, access_codes, answer_review, reports, setup,
)

from app.services.material_service import get_storage

log = logging.getLogger("app")


def docs_urls() -> tuple[str | None, str | None]:
    """Interactive API docs are for development; production does not publish a map of every endpoint."""
    if settings.ENVIRONMENT.lower() == "production":
        return None, None
    return "/api/docs", "/api/openapi.json"


_docs, _openapi = docs_urls()
app = FastAPI(
    title="Student Learning and Performance Analytics Platform",
    version="1.0.0",
    docs_url=_docs,
    openapi_url=_openapi,
)


@app.exception_handler(DataError)
async def _data_error(request: Request, exc: DataError) -> JSONResponse:
    # PostgreSQL refused a value the API let through (an id beyond 64 bits, a NUL character in text). The request's
    # transaction is rolled back when its session closes, so nothing was saved.
    log.info("Rejected unstorable value on %s %s: %s", request.method, request.url.path, exc.orig.__class__.__name__)
    return JSONResponse(status_code=422, content={
        "detail": "A value in this request is out of range or contains characters that cannot be stored."})

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=False,   # auth is a bearer header, not cookies
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["X-Total-Count"],
)


@app.get("/api/health", tags=["health"])
def health(db: Session = Depends(get_db)) -> dict:
    db.execute(text("SELECT 1"))
    return {"status": "ok", "database": "ok"}


@app.get("/api/health/storage", tags=["health"])
def storage_health() -> dict:
    get_storage().check()
    return {"status": "ok", "storage": "ok"}


for r in (setup.router, access_codes.router, profiles.router, auth.router, admin.router, courses.router, materials.router, questions.router, assessments.router, submissions.router,
          analytics.router, student.router, instructor.router, enrollments.catalog_router, enrollments.router,
          notifications.router, content.router, progress.router, assignments.router, messages.router, practice.router,
          answer_review.router, reports.router):
    app.include_router(r)
