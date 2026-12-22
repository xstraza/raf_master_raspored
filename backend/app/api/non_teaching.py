"""Neradni periodi pokrenutog semestra."""

import datetime

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.api.errors import Conflict, get_or_404
from app.api.schemas import NonTeachingPeriodCreate, NonTeachingPeriodOut, NonTeachingPeriodUpdate
from app.db import get_session
from app.models import ChangeLog, NonTeachingPeriod, Semester

router = APIRouter(tags=["neradni periodi"])

NOT_FOUND = "Neradni period ne postoji."


def check(semester: Semester, from_date: datetime.date, to_date: datetime.date, except_id: int | None) -> None:
    """Period je u opsegu semestra i ne preklapa se sa drugim periodom istog semestra."""
    if from_date > to_date:
        raise HTTPException(status_code=422, detail="Prvi dan perioda mora da bude pre poslednjeg.")
    if from_date < semester.start_date or to_date > semester.end_date:
        raise HTTPException(status_code=422, detail="Period mora da bude između prvog i poslednjeg dana nastave.")
    for other in semester.non_teaching_periods:
        if other.id != except_id and other.from_date <= to_date and from_date <= other.to_date:
            raise HTTPException(status_code=422, detail=f"Period se preklapa sa periodom „{other.label}”.")


def details(period: NonTeachingPeriod) -> dict:
    return {
        "from_date": period.from_date.isoformat(),
        "to_date": period.to_date.isoformat(),
        "label": period.label,
    }


def log(session: Session, period: NonTeachingPeriod, action: str, details: dict) -> None:
    session.add(ChangeLog(entity="non_teaching_period", entity_id=period.id, action=action, details=details))


@router.get("/semesters/{semester_id}/non-teaching-periods", response_model=list[NonTeachingPeriodOut])
def list_non_teaching_periods(semester_id: int, session: Session = Depends(get_session)):
    return get_or_404(session, Semester, semester_id, "Semestar ne postoji.").non_teaching_periods


@router.post(
    "/semesters/{semester_id}/non-teaching-periods",
    response_model=NonTeachingPeriodOut,
    status_code=status.HTTP_201_CREATED,
)
def create_non_teaching_period(
    semester_id: int, data: NonTeachingPeriodCreate, session: Session = Depends(get_session)
):
    semester = get_or_404(session, Semester, semester_id, "Semestar ne postoji.")
    if not semester.started:
        raise Conflict("Semestar nije pokrenut, pa nema neradne periode.")
    check(semester, data.from_date, data.to_date, except_id=None)

    period = NonTeachingPeriod(semester=semester, **data.model_dump())
    session.add(period)
    session.flush()
    log(session, period, "create", details(period))
    session.commit()
    return period


@router.patch("/non-teaching-periods/{period_id}", response_model=NonTeachingPeriodOut)
def update_non_teaching_period(
    period_id: int, data: NonTeachingPeriodUpdate, session: Session = Depends(get_session)
):
    period = get_or_404(session, NonTeachingPeriod, period_id, NOT_FOUND)
    changes = data.model_dump(exclude_unset=True)
    check(
        period.semester,
        changes.get("from_date", period.from_date),
        changes.get("to_date", period.to_date),
        except_id=period.id,
    )

    before = details(period)
    for field, value in changes.items():
        setattr(period, field, value)
    log(session, period, "update", {"from": before, "to": details(period)})
    session.commit()
    return period


@router.delete("/non-teaching-periods/{period_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_non_teaching_period(period_id: int, session: Session = Depends(get_session)):
    period = get_or_404(session, NonTeachingPeriod, period_id, NOT_FOUND)
    log(session, period, "delete", details(period))
    session.delete(period)
    session.commit()
