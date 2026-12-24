"""Događaji: jednokratna zauzeća učionica u pokrenutom semestru."""

import datetime

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app import audit
from app.api.errors import Conflict, get_or_404
from app.api.occupancy import events_between, room_taken_by
from app.api.schemas import EventCreate, EventOut, EventUpdate
from app.dated import in_semester, week_start
from app.db import get_session
from app.models import Event, Room, Semester

router = APIRouter(tags=["događaji"])

NOT_FOUND = "Događaj ne postoji."


def event_out(event: Event) -> EventOut:
    return EventOut(
        id=event.id,
        title=event.title,
        date=event.date,
        day=event.date.weekday(),
        start_slot=event.start_slot,
        duration_slots=event.duration_slots,
        room=event.room,
    )


def details(event: Event) -> dict:
    return {
        "title": event.title,
        "date": event.date.isoformat(),
        "start_slot": event.start_slot,
        "duration_slots": event.duration_slots,
        "room_id": event.room_id,
    }


def check(session: Session, semester: Semester, values: dict, ignore_event_id: int | None) -> None:
    """Događaj je u semestru i u mreži termina, a učionica je tada slobodna."""
    day, start_slot, duration = values["date"], values["start_slot"], values["duration_slots"]
    if not in_semester(semester, day):
        raise HTTPException(status_code=422, detail="Datum mora da bude između prvog i poslednjeg dana nastave.")
    if day.weekday() not in semester.days:
        raise HTTPException(status_code=422, detail="Dan nije radni dan semestra.")
    if start_slot + duration > semester.slots_per_day:
        raise HTTPException(status_code=422, detail="Događaj ne staje u dan od izabranog slota.")
    if session.get(Room, values["room_id"]) is None:
        raise HTTPException(status_code=422, detail="Učionica ne postoji.")

    taken_by = room_taken_by(session, semester, values["room_id"], day, start_slot, duration, ignore_event_id)
    if taken_by is not None:
        raise Conflict(f"Učionica je zauzeta. Događaj se preklapa sa {taken_by}.")


def locked_semester(session: Session, semester_id: int) -> Semester:
    """Zaključava semestar, da dva istovremena unosa ne bi zauzela istu učionicu."""
    semester = session.get(Semester, semester_id, with_for_update=True)
    if semester is None:
        raise HTTPException(status_code=404, detail="Semestar ne postoji.")
    return semester


@router.get("/semesters/{semester_id}/events", response_model=list[EventOut])
def list_events(semester_id: int, week: datetime.date | None = None, session: Session = Depends(get_session)):
    """Događaji semestra po datumu. Uz `week`, samo oni iz nedelje u kojoj je taj dan."""
    semester = get_or_404(session, Semester, semester_id, "Semestar ne postoji.")
    first, last = datetime.date.min, datetime.date.max
    if week is not None:
        first = week_start(week)
        last = first + datetime.timedelta(days=6)
    return [event_out(event) for event in events_between(session, semester.id, first, last)]


@router.post("/semesters/{semester_id}/events", response_model=EventOut, status_code=status.HTTP_201_CREATED)
def create_event(semester_id: int, data: EventCreate, session: Session = Depends(get_session)):
    semester = locked_semester(session, semester_id)
    if not semester.started:
        raise Conflict("Semestar nije pokrenut, pa nema događaje.")
    values = data.model_dump()
    check(session, semester, values, ignore_event_id=None)

    event = Event(semester=semester, **values)
    session.add(event)
    session.flush()
    audit.record(session, "event", event.id, "create", details(event), subject=event.title, semester=semester)
    session.commit()
    return event_out(event)


@router.patch("/events/{event_id}", response_model=EventOut)
def update_event(event_id: int, data: EventUpdate, session: Session = Depends(get_session)):
    event = get_or_404(session, Event, event_id, NOT_FOUND)
    semester = locked_semester(session, event.semester_id)
    before = details(event)
    values = {**before, "date": event.date, **data.model_dump(exclude_unset=True)}
    check(session, semester, values, ignore_event_id=event.id)

    for field, value in values.items():
        setattr(event, field, value)
    changes = {"from": before, "to": details(event)}
    audit.record(session, "event", event.id, "update", changes, subject=event.title, semester=semester)
    session.commit()
    return event_out(event)


@router.delete("/events/{event_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_event(event_id: int, session: Session = Depends(get_session)):
    event = get_or_404(session, Event, event_id, NOT_FOUND)
    audit.record(session, "event", event.id, "delete", details(event), subject=event.title, semester=event.semester)
    session.delete(event)
    session.commit()
