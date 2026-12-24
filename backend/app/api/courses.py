from fastapi import APIRouter, Depends, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app import audit
from app.api.errors import Conflict, count, get_or_404
from app.api.schemas import CourseCreate, CourseOut, CourseUpdate
from app.api.search import escape_like
from app.api.study_programs import programs_by_id
from app.db import get_session
from app.models import Allocation, Course, StudyProgram

router = APIRouter(tags=["predmeti"])

NOT_FOUND = "Predmet ne postoji."

LOGGED = (
    "name",
    "study_semester",
    "lecture_hours",
    "exercise_hours",
    "practicum_hours",
    "mandatory",
    "lecture_sessions",
    "exercise_sessions",
)


def logged(course: Course) -> dict:
    programs = sorted(program.code for program in course.study_programs)
    return {**{field: getattr(course, field) for field in LOGGED}, "study_programs": programs}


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


@router.post("/courses", response_model=CourseOut, status_code=status.HTTP_201_CREATED)
def create_course(data: CourseCreate, session: Session = Depends(get_session)):
    fields = data.model_dump(exclude={"study_program_ids"})
    course = Course(**fields, study_programs=programs_by_id(session, data.study_program_ids))
    session.add(course)
    session.flush()
    audit.record(session, "course", course.id, "create", logged(course), subject=course.name)
    session.commit()
    return course


@router.patch("/courses/{course_id}", response_model=CourseOut)
def update_course(course_id: int, data: CourseUpdate, session: Session = Depends(get_session)):
    """Menja samo predmet. Postojeći časovi i raspodele ostaju kakvi jesu."""
    course = get_or_404(session, Course, course_id, NOT_FOUND)
    changes = data.model_dump(exclude_unset=True)
    before = logged(course)
    if "study_program_ids" in changes:
        course.study_programs = programs_by_id(session, changes.pop("study_program_ids"))
    for field, value in changes.items():
        setattr(course, field, value)
    details = audit.difference(before, logged(course))
    if details:
        audit.record(session, "course", course.id, "update", details, subject=course.name)
    session.commit()
    return course


@router.delete("/courses/{course_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_course(course_id: int, session: Session = Depends(get_session)):
    course = get_or_404(session, Course, course_id, NOT_FOUND)
    allocations = count(session, Allocation, Allocation.course_id == course.id)
    if allocations:
        raise Conflict(f"Predmet ne može da se obriše jer ima raspodele. Broj raspodela: {allocations}.")
    audit.record(session, "course", course.id, "delete", logged(course), subject=course.name)
    session.delete(course)
    session.commit()
