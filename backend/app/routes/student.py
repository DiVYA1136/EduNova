from datetime import datetime

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.database import get_db
from app.dependencies import require_student
from app.models import Course, Recommendation, User

router = APIRouter(prefix="/api/student", tags=["student"])


class MaterialLink(BaseModel):
    id: int
    title: str
    topic: str


class RecommendationOut(BaseModel):
    id: int
    course_id: int
    course_title: str
    topic: str
    score_percentage: float
    message: str
    study_points: list[str]
    materials: list[MaterialLink]
    created_at: datetime


@router.get("/recommendations", response_model=list[RecommendationOut])
def my_recommendations(user: User = Depends(require_student), db: Session = Depends(get_db)):
    rows = db.execute(select(Recommendation, Course.title).join(Course, Course.id == Recommendation.course_id)
                      .options(selectinload(Recommendation.materials))
                      .where(Recommendation.student_id == user.id, Recommendation.is_active)
                      .order_by(Recommendation.score_percentage, Recommendation.topic)).all()
    return [RecommendationOut(id=r.id, course_id=r.course_id, course_title=ct, topic=r.topic,
                              score_percentage=float(r.score_percentage), message=r.message,
                              study_points=r.study_points,
                              materials=[MaterialLink(id=m.id, title=m.title, topic=m.topic) for m in r.materials],
                              created_at=r.created_at) for r, ct in rows]
