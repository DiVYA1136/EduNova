from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import require_instructor
from app.models import User
from app.services import analytics_service

router = APIRouter(prefix="/api/instructor", tags=["instructor"])


@router.get("/dashboard")
def dashboard(user: User = Depends(require_instructor), db: Session = Depends(get_db)):
    """Alias of /api/analytics/instructor for the instructor home page."""
    return analytics_service.instructor_dashboard(db, user.id)
