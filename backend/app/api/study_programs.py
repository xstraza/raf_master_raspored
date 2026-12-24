from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import audit
from app.api.errors import Conflict, count, get_or_404
from app.api.schemas import StudyProgramCreate, StudyProgramOut, StudyProgramUpdate
from app.db import get_session
from app.models import StudentGroup, StudyProgram
from app.models.master import course_study_programs

router = APIRouter(tags=["studijski programi"])

NOT_FOUND = "Studijski program ne postoji."


def logged(program: StudyProgram) -> dict:
    return {"code": program.code, "name": program.name}


def programs_by_id(session: Session, ids: list[int]) -> list[StudyProgram]:
    """Programi sa zadatim id-jevima. Nepoznat id je neispravan unos."""
    programs = session.scalars(select(StudyProgram).where(StudyProgram.id.in_(ids))).all()
    if len(programs) != len(set(ids)):
        raise HTTPException(status_code=422, detail=NOT_FOUND)
    return list(programs)


def check_code_is_free(session: Session, code: str, except_id: int | None = None) -> None:
    query = select(StudyProgram.id).where(StudyProgram.code == code)
    if except_id is not None:
        query = query.where(StudyProgram.id != except_id)
    if session.scalars(query).first() is not None:
        raise Conflict("Studijski program sa ovom oznakom već postoji.")


@router.get("/study-programs", response_model=list[StudyProgramOut])
def list_study_programs(session: Session = Depends(get_session)):
    return session.scalars(select(StudyProgram).order_by(StudyProgram.code)).all()


@router.post("/study-programs", response_model=StudyProgramOut, status_code=status.HTTP_201_CREATED)
def create_study_program(data: StudyProgramCreate, session: Session = Depends(get_session)):
    check_code_is_free(session, data.code)
    program = StudyProgram(**data.model_dump())
    session.add(program)
    session.flush()
    audit.record(session, "study_program", program.id, "create", logged(program), subject=program.code)
    session.commit()
    return program


@router.patch("/study-programs/{program_id}", response_model=StudyProgramOut)
def update_study_program(program_id: int, data: StudyProgramUpdate, session: Session = Depends(get_session)):
    program = get_or_404(session, StudyProgram, program_id, NOT_FOUND)
    changes = data.model_dump(exclude_unset=True)
    if "code" in changes:
        check_code_is_free(session, changes["code"], except_id=program.id)
    before = logged(program)
    for field, value in changes.items():
        setattr(program, field, value)
    details = audit.difference(before, logged(program))
    if details:
        audit.record(session, "study_program", program.id, "update", details, subject=program.code)
    session.commit()
    return program


@router.delete("/study-programs/{program_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_study_program(program_id: int, confirm: bool = False, session: Session = Depends(get_session)):
    """Program sa grupama ne može da se obriše. Program naveden na predmetima traži potvrdu."""
    program = get_or_404(session, StudyProgram, program_id, NOT_FOUND)
    groups = count(session, StudentGroup, StudentGroup.study_program_id == program.id)
    if groups:
        raise Conflict(
            f"Studijski program ne može da se obriše jer ima grupe studenata. Broj grupa: {groups}."
        )
    courses = count(session, course_study_programs, course_study_programs.c.study_program_id == program.id)
    if courses and not confirm:
        raise Conflict(
            f"Studijski program je naveden na predmetima i brisanjem se uklanja sa njih. Broj predmeta: {courses}.",
            can_confirm=True,
        )
    details = {**logged(program), "removed_from_courses": courses}
    audit.record(session, "study_program", program.id, "delete", details, subject=program.code)
    session.delete(program)
    session.commit()
