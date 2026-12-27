"""Course modules and lessons (authored by the course's instructor) and lesson completion (students)."""
from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from app.database import get_db
from app.dependencies import ensure_course_access, get_current_user, require_student
from app.models import CourseModule, Enrollment, Lesson, LessonProgress, Material, Role, User
from app.schemas.content import LessonIn, LessonOut, LessonUpdate, MaterialBrief, ModuleIn, ModuleOut, ModuleUpdate
from app.services.notification_service import notify

router = APIRouter(prefix="/api", tags=["content"])


def _lesson_out(l: Lesson, done: set[int]) -> LessonOut:
    return LessonOut(id=l.id, module_id=l.module_id, title=l.title, content=l.content, video_url=l.video_url,
                     material=MaterialBrief.model_validate(l.material) if l.material else None, position=l.position,
                     completed=l.id in done)


def _module_out(m: CourseModule, done: set[int]) -> ModuleOut:
    lessons = [_lesson_out(l, done) for l in m.lessons]
    return ModuleOut(id=m.id, course_id=m.course_id, title=m.title, description=m.description, position=m.position,
                     lessons=lessons, completed=bool(lessons) and all(l.completed for l in lessons))


def _completed_ids(db: Session, student_id: int, lesson_ids: list[int]) -> set[int]:
    if not lesson_ids:
        return set()
    return set(db.scalars(select(LessonProgress.lesson_id).where(LessonProgress.student_id == student_id,
                                                                 LessonProgress.lesson_id.in_(lesson_ids))))


def _module(db: Session, module_id: int, user: User, manage: bool) -> CourseModule:
    m = db.get(CourseModule, module_id)
    if m is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Module not found")
    ensure_course_access(db, m.course_id, user, manage=manage)
    return m


def _lesson(db: Session, lesson_id: int, user: User, manage: bool) -> Lesson:
    l = db.get(Lesson, lesson_id)
    if l is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Lesson not found")
    ensure_course_access(db, l.module.course_id, user, manage=manage)
    return l


def _check_material(db: Session, material_id: int | None, course_id: int) -> None:
    if material_id is None:
        return
    mat = db.get(Material, material_id)
    if mat is None or mat.course_id != course_id:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "The attached material must belong to this course")


@router.get("/courses/{course_id}/modules", response_model=list[ModuleOut])
def list_modules(course_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Students see content only for courses they are enrolled in (approved)."""
    ensure_course_access(db, course_id, user)
    modules = db.scalars(select(CourseModule).where(CourseModule.course_id == course_id)
                         .options(selectinload(CourseModule.lessons).selectinload(Lesson.material))
                         .order_by(CourseModule.position, CourseModule.id)).all()
    done = set()
    if user.role == Role.STUDENT:
        done = _completed_ids(db, user.id, [l.id for m in modules for l in m.lessons])
    return [_module_out(m, done) for m in modules]


@router.post("/courses/{course_id}/modules", response_model=ModuleOut, status_code=status.HTTP_201_CREATED)
def create_module(course_id: int, data: ModuleIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    ensure_course_access(db, course_id, user, manage=True)
    m = CourseModule(course_id=course_id, **data.model_dump(), created_by=user.id)
    db.add(m)
    db.commit()
    db.refresh(m)
    return _module_out(m, set())


@router.put("/modules/{module_id}", response_model=ModuleOut)
def update_module(module_id: int, data: ModuleUpdate, user: User = Depends(get_current_user),
                  db: Session = Depends(get_db)):
    m = _module(db, module_id, user, manage=True)
    for k, v in data.model_dump(exclude_unset=True).items():
        if v is not None:
            setattr(m, k, v)
    db.commit()
    db.refresh(m)
    return _module_out(m, set())


@router.delete("/modules/{module_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_module(module_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    db.delete(_module(db, module_id, user, manage=True))
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/modules/{module_id}/lessons", response_model=LessonOut, status_code=status.HTTP_201_CREATED)
def create_lesson(module_id: int, data: LessonIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    m = _module(db, module_id, user, manage=True)
    _check_material(db, data.material_id, m.course_id)
    lesson = Lesson(module_id=m.id, **data.model_dump(), created_by=user.id)
    db.add(lesson)
    db.flush()
    students = db.scalars(select(Enrollment.student_id).where(Enrollment.course_id == m.course_id)).all()
    notify(db, students, "content.new", f"New lesson: {lesson.title}",
           f"Added to {m.title}.", f"/student/courses/{m.course_id}")
    db.commit()
    db.refresh(lesson)
    return _lesson_out(lesson, set())


@router.put("/lessons/{lesson_id}", response_model=LessonOut)
def update_lesson(lesson_id: int, data: LessonUpdate, user: User = Depends(get_current_user),
                  db: Session = Depends(get_db)):
    lesson = _lesson(db, lesson_id, user, manage=True)
    fields = data.model_dump(exclude_unset=True)
    if "material_id" in fields:
        _check_material(db, fields["material_id"], lesson.module.course_id)
    for k, v in fields.items():
        if v is not None or k == "material_id":
            setattr(lesson, k, v)
    db.commit()
    db.refresh(lesson)
    return _lesson_out(lesson, set())


@router.delete("/lessons/{lesson_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_lesson(lesson_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    db.delete(_lesson(db, lesson_id, user, manage=True))
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/lessons/{lesson_id}/complete")
def complete_lesson(lesson_id: int, user: User = Depends(require_student), db: Session = Depends(get_db)) -> dict:
    lesson = _lesson(db, lesson_id, user, manage=False)
    if not _completed_ids(db, user.id, [lesson.id]):
        db.add(LessonProgress(student_id=user.id, lesson_id=lesson.id))
        try:
            db.commit()
        except IntegrityError:  # a concurrent double-click: already recorded
            db.rollback()
    return {"lesson_id": lesson.id, "completed": True}


@router.delete("/lessons/{lesson_id}/complete", status_code=status.HTTP_204_NO_CONTENT)
def uncomplete_lesson(lesson_id: int, user: User = Depends(require_student), db: Session = Depends(get_db)):
    lesson = _lesson(db, lesson_id, user, manage=False)
    row = db.scalar(select(LessonProgress).where(LessonProgress.student_id == user.id,
                                                 LessonProgress.lesson_id == lesson.id))
    if row:
        db.delete(row)
        db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
