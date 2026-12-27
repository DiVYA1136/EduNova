from urllib.parse import quote

from fastapi import APIRouter, Depends, File, Form, HTTPException, Response, UploadFile, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import ensure_course_access, ensure_instructor_owns_course, get_current_user, require_instructor
from app.models import Material, User
from app.schemas.material import MaterialOut
from app.services import material_service

router = APIRouter(prefix="/api/materials", tags=["materials"])


def _get_material(db: Session, material_id: int) -> Material:
    m = db.get(Material, material_id)
    if m is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Material not found")
    return m


@router.post("/upload", response_model=MaterialOut, status_code=status.HTTP_201_CREATED)
def upload_material(
    course_id: int = Form(...),
    title: str = Form(..., min_length=2, max_length=200),
    description: str = Form("", max_length=5000),
    topic: str = Form("", max_length=120),
    file: UploadFile = File(...),
    user: User = Depends(require_instructor),
    db: Session = Depends(get_db),
):
    ensure_instructor_owns_course(db, course_id, user)
    return material_service.save_material(db, course_id=course_id, user=user, title=title,
                                          description=description, topic=topic, file=file)


@router.get("/course/{course_id}", response_model=list[MaterialOut])
def list_course_materials(course_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    ensure_course_access(db, course_id, user)
    return db.execute(select(Material).where(Material.course_id == course_id)
                      .order_by(Material.topic, Material.title)).scalars().all()


@router.get("/{material_id}/download")
def download_material(material_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    m = _get_material(db, material_id)
    ensure_course_access(db, m.course_id, user)
    data = material_service.get_storage().read(m.storage_key)
    return Response(content=data, media_type=m.content_type, headers={
        "Content-Disposition": f"attachment; filename*=UTF-8''{quote(m.original_filename)}",
        "X-Content-Type-Options": "nosniff",
    })


@router.delete("/{material_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_material(material_id: int, user: User = Depends(require_instructor), db: Session = Depends(get_db)):
    m = _get_material(db, material_id)
    ensure_instructor_owns_course(db, m.course_id, user)
    material_service.delete_material(db, m)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
