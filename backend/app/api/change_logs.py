"""Pregled evidencije izmena. Zapise upisuje `app.audit`, a ovde se samo čitaju."""

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.api.errors import get_or_404
from app.api.schemas import ChangeLogOut
from app.db import get_session
from app.models import ChangeLog, Semester

router = APIRouter(tags=["evidencija izmena"])

PAGE = 100
MAX_PAGE = 500


@router.get("/change-logs", response_model=list[ChangeLogOut])
def list_change_logs(
    semester_id: int | None = None,
    entity: list[str] | None = Query(default=None),
    before: int | None = Query(default=None, ge=1),
    limit: int = Query(default=PAGE, ge=1, le=MAX_PAGE),
    session: Session = Depends(get_session),
):
    """Zapisi evidencije, najnoviji prvi.

    `semester_id` ostavlja izmene jednog semestra, a `entity` izabrane vrste podataka.
    `before` je id poslednjeg već prikazanog zapisa, za sledeću stranu.
    """
    query = select(ChangeLog).options(selectinload(ChangeLog.user)).order_by(ChangeLog.id.desc()).limit(limit)
    if semester_id is not None:
        semester = get_or_404(session, Semester, semester_id, "Semestar ne postoji.")
        query = query.where(ChangeLog.academic_year == semester.academic_year, ChangeLog.term == semester.term)
    if entity:
        query = query.where(ChangeLog.entity.in_(entity))
    if before is not None:
        query = query.where(ChangeLog.id < before)
    return [
        ChangeLogOut(
            id=log.id,
            at=log.at,
            user=None if log.user is None else log.user.full_name,
            entity=log.entity,
            action=log.action,
            subject=log.subject,
            academic_year=log.academic_year,
            term=log.term,
            details=log.details,
        )
        for log in session.scalars(query)
    ]
