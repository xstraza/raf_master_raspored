from fastapi import APIRouter, Depends, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app import audit
from app.api.errors import Conflict, count, get_or_404
from app.api.schemas import TeacherCreate, TeacherOut, TeacherUpdate
from app.api.search import escape_like
from app.constraints import time_window
from app.db import get_session
from app.models import Allocation, ClassSession, Teacher, TeacherTitle

NOT_FOUND = "Nastavnik ne postoji."

router = APIRouter(tags=["nastavnici"])


def logged(teacher: Teacher) -> dict:
    """Imejl je lični podatak koji evidenciji ne treba. Beleži se samo da je promenjen."""
    return {"first_name": teacher.first_name, "last_name": teacher.last_name, "title": teacher.title}


@router.get("/teachers", response_model=list[TeacherOut])
def list_teachers(
    q: str | None = None,
    title: TeacherTitle | None = None,
    session: Session = Depends(get_session),
):
    """Nastavnici po prezimenu i imenu. `q` traži deo imena ili prezimena."""
    query = select(Teacher).order_by(Teacher.last_name, Teacher.first_name, Teacher.id)
    if title is not None:
        query = query.where(Teacher.title == title)
    for word in (q or "").split():
        pattern = f"%{escape_like(word)}%"
        query = query.where(Teacher.first_name.ilike(pattern, escape="\\") | Teacher.last_name.ilike(pattern, escape="\\"))
    return session.scalars(query).all()


def check_email_is_free(session: Session, email: str | None, except_id: int | None = None) -> None:
    if email is None:
        return
    query = select(Teacher.id).where(func.lower(Teacher.email) == email.lower())
    if except_id is not None:
        query = query.where(Teacher.id != except_id)
    if session.scalars(query).first() is not None:
        raise Conflict("Nastavnik sa ovim imejlom već postoji.")


@router.post("/teachers", response_model=TeacherOut, status_code=status.HTTP_201_CREATED)
def create_teacher(data: TeacherCreate, session: Session = Depends(get_session)):
    check_email_is_free(session, data.email)
    teacher = Teacher(**data.model_dump())
    session.add(teacher)
    session.flush()
    audit.record(session, "teacher", teacher.id, "create", logged(teacher), subject=audit.teacher_name(teacher))
    session.commit()
    return teacher


@router.patch("/teachers/{teacher_id}", response_model=TeacherOut)
def update_teacher(teacher_id: int, data: TeacherUpdate, session: Session = Depends(get_session)):
    teacher = get_or_404(session, Teacher, teacher_id, NOT_FOUND)
    changes = data.model_dump(exclude_unset=True)
    if "email" in changes:
        check_email_is_free(session, changes["email"], except_id=teacher.id)
    before, email = logged(teacher), teacher.email
    for field, value in changes.items():
        setattr(teacher, field, value)
    details = audit.difference(before, logged(teacher)) or {}
    if teacher.email != email:
        details["email_changed"] = True
    if details:
        audit.record(session, "teacher", teacher.id, "update", details, subject=audit.teacher_name(teacher))
    session.commit()
    return teacher


@router.delete("/teachers/{teacher_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_teacher(teacher_id: int, session: Session = Depends(get_session)):
    teacher = get_or_404(session, Teacher, teacher_id, NOT_FOUND)
    allocations = count(session, Allocation, Allocation.teacher_id == teacher.id)
    class_sessions = count(session, ClassSession, ClassSession.teacher_id == teacher.id)
    if allocations or class_sessions:
        raise Conflict(
            "Nastavnik ne može da se obriše jer se koristi. "
            f"Broj raspodela: {allocations}, broj časova: {class_sessions}."
        )
    # Ograničenja nose nastavnika u parametrima, pa ih baza ne briše sama.
    time_window.delete_teacher_windows(session, teacher.id)
    audit.record(session, "teacher", teacher.id, "delete", logged(teacher), subject=audit.teacher_name(teacher))
    session.delete(teacher)
    session.commit()
