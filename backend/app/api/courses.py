from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.api.schemas import CourseOut, StudyProgramOut
from app.api.search import escape_like
from app.db import get_session
from app.models import Course, StudyProgram

router = APIRouter(tags=["predmeti"])


@router.get("/study-programs", response_model=list[StudyProgramOut])
def list_study_programs(session: Session = Depends(get_session)):
    return session.scalars(select(StudyProgram).order_by(StudyProgram.code)).all()


@router.get("/courses", response_model=list[CourseOut])
def list_courses(
    q: str | None = None,
    study_program_id: int | None = None,
    study_semester: int | None = Query(default=None, ge=1, le=8),
    session: Session = Depends(get_session),
):
    """Predmeti po semestru studija i nazivu. `q` traži deo naziva."""
    query = (
        select(Course)
        .options(selectinload(Course.study_programs))
        .order_by(Course.study_semester, Course.name, Course.id)
    )
    if study_program_id is not None:
        query = query.where(Course.study_programs.any(StudyProgram.id == study_program_id))
    if study_semester is not None:
        query = query.where(Course.study_semester == study_semester)
    if q and q.strip():
        query = query.where(Course.name.ilike(f"%{escape_like(q.strip())}%", escape="\\"))
    return session.scalars(query).all()
