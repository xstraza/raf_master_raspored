from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app import audit
from app.api.errors import Conflict, count, get_or_404
from app.api.schemas import StudentGroupCreate, StudentGroupOut, StudentGroupUpdate
from app.db import get_session
from app.models import Semester, StudentGroup, StudyProgram
from app.models.semester import class_session_student_groups

router = APIRouter(tags=["grupe studenata"])

NOT_FOUND = "Grupa studenata ne postoji."
SEMESTER_NOT_FOUND = "Semestar ne postoji."


def logged(group: StudentGroup) -> dict:
    program = group.study_program
    return {
        "name": group.name,
        "study_program": None if program is None else program.code,
        "study_year": group.study_year,
        "size": group.size,
    }


def log(session: Session, group: StudentGroup, action: str, details: dict) -> None:
    audit.record(session, "student_group", group.id, action, details, subject=group.name, semester=group.semester)


def check_name_is_free(session: Session, semester_id: int, name: str, except_id: int | None = None) -> None:
    query = select(StudentGroup.id).where(StudentGroup.semester_id == semester_id, StudentGroup.name == name)
    if except_id is not None:
        query = query.where(StudentGroup.id != except_id)
    if session.scalars(query).first() is not None:
        raise Conflict("Grupa sa ovim nazivom već postoji u semestru.")


def check_program_exists(session: Session, program_id: int | None) -> None:
    if program_id is not None and session.get(StudyProgram, program_id) is None:
        raise HTTPException(status_code=422, detail="Studijski program ne postoji.")


@router.get("/semesters/{semester_id}/student-groups", response_model=list[StudentGroupOut])
def list_student_groups(semester_id: int, session: Session = Depends(get_session)):
    """Grupe jednog semestra po nazivu."""
    get_or_404(session, Semester, semester_id, SEMESTER_NOT_FOUND)
    query = (
        select(StudentGroup)
        .where(StudentGroup.semester_id == semester_id)
        .options(selectinload(StudentGroup.study_program))
        .order_by(StudentGroup.name, StudentGroup.id)
    )
    return session.scalars(query).all()


@router.post(
    "/semesters/{semester_id}/student-groups",
    response_model=StudentGroupOut,
    status_code=status.HTTP_201_CREATED,
)
def create_student_group(semester_id: int, data: StudentGroupCreate, session: Session = Depends(get_session)):
    get_or_404(session, Semester, semester_id, SEMESTER_NOT_FOUND)
    check_program_exists(session, data.study_program_id)
    check_name_is_free(session, semester_id, data.name)
    group = StudentGroup(semester_id=semester_id, **data.model_dump())
    session.add(group)
    session.flush()
    log(session, group, "create", logged(group))
    session.commit()
    return group


@router.patch("/student-groups/{group_id}", response_model=StudentGroupOut)
def update_student_group(group_id: int, data: StudentGroupUpdate, session: Session = Depends(get_session)):
    """Semestar grupe ne može da se promeni."""
    group = get_or_404(session, StudentGroup, group_id, NOT_FOUND)
    changes = data.model_dump(exclude_unset=True)
    check_program_exists(session, changes.get("study_program_id"))
    if "name" in changes:
        check_name_is_free(session, group.semester_id, changes["name"], except_id=group.id)
    before = logged(group)
    for field, value in changes.items():
        setattr(group, field, value)
    session.flush()
    session.refresh(group, ["study_program"])
    details = audit.difference(before, logged(group))
    if details:
        log(session, group, "update", details)
    session.commit()
    return group


@router.delete("/student-groups/{group_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_student_group(group_id: int, confirm: bool = False, session: Session = Depends(get_session)):
    """Grupa navedena na časovima traži potvrdu. Časovi ostaju, bez te grupe."""
    group = get_or_404(session, StudentGroup, group_id, NOT_FOUND)
    class_sessions = count(
        session, class_session_student_groups, class_session_student_groups.c.student_group_id == group.id
    )
    if class_sessions and not confirm:
        raise Conflict(
            f"Grupa je navedena na časovima i brisanjem se uklanja sa njih. Broj časova: {class_sessions}.",
            can_confirm=True,
        )
    log(session, group, "delete", {**logged(group), "removed_from_class_sessions": class_sessions})
    session.delete(group)
    session.commit()
    # Veze sa časovima briše baza, pa učitani časovi moraju ponovo da se pročitaju.
    session.expire_all()
