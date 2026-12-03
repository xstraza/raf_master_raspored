from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.schemas import TeacherOut
from app.api.search import escape_like
from app.db import get_session
from app.models import Teacher, TeacherTitle

router = APIRouter(tags=["nastavnici"])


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
