"""Izmene termina: otkazivanje jednog termina časa u pokrenutom semestru, nadoknada i stanje."""

import datetime

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.api.errors import Conflict, get_or_404
from app.api.occupancy import calendar, class_meets_event, makeup_conflict
from app.api.placements import placement_out
from app.api.schemas import ChangeStatus, Makeup, OccurrenceCancel, OccurrenceChangeOut, OccurrenceChangeUpdate
from app.dated import Calendar, Occurrence, in_semester, week_start
from app.db import get_session
from app.models import ChangeLog, OccurrenceChange, Room, Semester

router = APIRouter(tags=["izmene termina"])

NOT_FOUND = "Izmena termina ne postoji."


def original(dated: Calendar, change: OccurrenceChange) -> Occurrence:
    """Otkazan termin, kakav je bio kad je otkazan.

    Izmena nastala pre nego što su se slot i učionica čuvali uzima ih iz onoga što
    za čas sada važi u toj nedelji.
    """
    placement = next(p for p in dated.placements if p.class_session_id == change.class_session_id)
    if change.original_room is not None:
        return Occurrence(
            placement=placement,
            date=change.original_date,
            start_slot=change.original_start_slot,
            room=change.original_room,
        )
    regular = dated.regular(placement, change.week_start)
    if regular is not None:
        return regular
    slot = dated.move_for(change.class_session_id, change.week_start) or placement
    return Occurrence(placement=placement, date=change.original_date, start_slot=slot.start_slot, room=slot.room)


def today() -> datetime.date:
    return datetime.date.today()


def status_of(change: OccurrenceChange, day: datetime.date) -> ChangeStatus:
    """Stanje izmene termina na dati dan. Nadoknada je prošla od dana posle svog datuma."""
    if change.no_makeup:
        return "no_makeup"
    if change.new_date is None:
        return "pending"
    return "made_up" if change.new_date < day else "scheduled"


def change_out(dated: Calendar, change: OccurrenceChange) -> OccurrenceChangeOut:
    occurrence, makeup = original(dated, change), dated.makeup(change)
    return OccurrenceChangeOut(
        id=change.id,
        reason=change.reason,
        original=placement_out(occurrence.placement, occurrence),
        makeup=None if makeup is None else placement_out(makeup.placement, makeup),
        no_makeup=bool(change.no_makeup),
        status=status_of(change, today()),
    )


def details(change: OccurrenceChange) -> dict:
    return {
        "class_session_id": change.class_session_id,
        "original_date": change.original_date.isoformat(),
        "reason": change.reason,
        "makeup": makeup_details(change),
    }


def makeup_details(change: OccurrenceChange) -> dict | None:
    if change.new_date is None:
        return None
    return {"date": change.new_date.isoformat(), "start_slot": change.new_start_slot, "room_id": change.new_room_id}


def schedule_makeup(session: Session, dated: Calendar, change: OccurrenceChange, data: Makeup) -> None:
    """Upisuje nadoknadu u izmenu termina, ako je u semestru i u mreži termina i ako su svi slobodni."""
    semester = dated.semester
    duration = change.class_session.duration_slots
    if not in_semester(semester, data.date):
        raise HTTPException(status_code=422, detail="Datum mora da bude između prvog i poslednjeg dana nastave.")
    if data.date.weekday() not in semester.days:
        raise HTTPException(status_code=422, detail="Dan nije radni dan semestra.")
    if data.start_slot + duration > semester.slots_per_day:
        raise HTTPException(status_code=422, detail="Čas ne staje u dan od izabranog slota.")
    if change.no_makeup:
        raise Conflict("Termin je označen kao „bez nadoknade”. Prvo skinite oznaku.")
    room = session.get(Room, data.room_id)
    if room is None:
        raise HTTPException(status_code=422, detail="Učionica ne postoji.")

    placement = dated.placement_of(change.class_session_id)
    makeup = Occurrence(placement=placement, date=data.date, start_slot=data.start_slot, room=room, makeup_of=change)
    conflict = makeup_conflict(session, dated, makeup)
    if conflict is not None:
        raise Conflict(conflict)
    change.new_date, change.new_start_slot, change.new_room = data.date, data.start_slot, room
    # Evidencija izmena čita id pre nego što ga upis u bazu popuni iz veze.
    change.new_room_id = room.id


def locked(session: Session, change_id: int) -> tuple[OccurrenceChange, Semester]:
    """Izmena termina i njen semestar, zaključan da dva istovremena unosa ne bi zauzela isti termin."""
    change = get_or_404(session, OccurrenceChange, change_id, NOT_FOUND)
    semester = session.get(Semester, change.class_session.allocation.semester_id, with_for_update=True)
    return change, semester


@router.get("/semesters/{semester_id}/occurrence-changes", response_model=list[OccurrenceChangeOut])
def list_occurrence_changes(semester_id: int, session: Session = Depends(get_session)):
    """Izmene termina semestra, po prvobitnom datumu."""
    semester = get_or_404(session, Semester, semester_id, "Semestar ne postoji.")
    dated = calendar(session, semester)
    return [change_out(dated, change) for change in dated.changes]


@router.post(
    "/semesters/{semester_id}/occurrence-changes",
    response_model=OccurrenceChangeOut,
    status_code=status.HTTP_201_CREATED,
)
def cancel_occurrence(semester_id: int, data: OccurrenceCancel, session: Session = Depends(get_session)):
    """Otkazuje jedan termin časa. Čas se te nedelje ne održava, a učionica je slobodna."""
    semester = session.get(Semester, semester_id, with_for_update=True)
    if semester is None:
        raise HTTPException(status_code=404, detail="Semestar ne postoji.")
    if not semester.started:
        raise Conflict("Semestar nije pokrenut, pa nema termine po datumima.")

    dated = calendar(session, semester)
    placement = next((p for p in dated.placements if p.class_session_id == data.class_session_id), None)
    if placement is None:
        raise HTTPException(status_code=422, detail="Čas nije u rasporedu ovog semestra.")
    monday = week_start(data.date)
    if dated.change_for(placement.class_session_id, monday) is not None:
        raise Conflict("Termin ovog časa je u toj nedelji već otkazan.")
    regular = dated.regular(placement, monday)
    if regular is None or regular.date != data.date:
        raise HTTPException(status_code=422, detail="Čas se tog datuma ne održava.")

    change = OccurrenceChange(
        class_session=placement.class_session,
        class_session_id=placement.class_session_id,
        week_start=monday,
        original_date=data.date,
        original_start_slot=regular.start_slot,
        original_room=regular.room,
        reason=data.reason,
    )
    if data.makeup is not None:
        # Otkazan termin više ne zauzima svoje mesto, pa nadoknada sme da se preklopi sa njim.
        dated.changes.append(change)
        schedule_makeup(session, dated, change, data.makeup)
    session.add(change)
    session.flush()
    action = "cancel" if data.makeup is None else "move"
    session.add(ChangeLog(entity="occurrence_change", entity_id=change.id, action=action, details=details(change)))
    session.commit()
    return change_out(calendar(session, semester), change)


@router.put("/occurrence-changes/{change_id}/makeup", response_model=OccurrenceChangeOut)
def set_makeup(change_id: int, data: Makeup, session: Session = Depends(get_session)):
    """Zakazuje nadoknadu otkazanog termina, ili je premešta ako već postoji."""
    change, semester = locked(session, change_id)
    dated = calendar(session, semester)
    before = makeup_details(change)
    schedule_makeup(session, dated, change, data)
    session.add(
        ChangeLog(
            entity="occurrence_change",
            entity_id=change.id,
            action="makeup",
            details={"from": before, "to": makeup_details(change)},
        )
    )
    session.commit()
    return change_out(calendar(session, semester), change)


@router.patch("/occurrence-changes/{change_id}", response_model=OccurrenceChangeOut)
def update_change(change_id: int, data: OccurrenceChangeUpdate, session: Session = Depends(get_session)):
    """Označava da se otkazan termin neće nadoknaditi, ili skida tu oznaku."""
    change, semester = locked(session, change_id)
    if data.no_makeup and change.new_date is not None:
        raise Conflict("Termin ima nadoknadu, pa ne može da bude „bez nadoknade”. Prvo uklonite nadoknadu.")
    if change.no_makeup != data.no_makeup:
        change.no_makeup = data.no_makeup
        session.add(
            ChangeLog(
                entity="occurrence_change",
                entity_id=change.id,
                action="no_makeup",
                details={"no_makeup": data.no_makeup},
            )
        )
    session.commit()
    return change_out(calendar(session, semester), change)


@router.delete("/occurrence-changes/{change_id}/makeup", response_model=OccurrenceChangeOut)
def remove_makeup(change_id: int, session: Session = Depends(get_session)):
    """Uklanja nadoknadu. Termin ostaje otkazan i ponovo čeka nadoknadu."""
    change, semester = locked(session, change_id)
    if change.new_date is None:
        raise Conflict("Termin nema nadoknadu.")
    before = makeup_details(change)
    change.new_date, change.new_start_slot, change.new_room = None, None, None
    session.add(
        ChangeLog(
            entity="occurrence_change", entity_id=change.id, action="makeup", details={"from": before, "to": None}
        )
    )
    session.commit()
    return change_out(calendar(session, semester), change)


@router.delete("/occurrence-changes/{change_id}", status_code=status.HTTP_204_NO_CONTENT)
def restore_occurrence(change_id: int, session: Session = Depends(get_session)):
    """Poništava izmenu termina, sa nadoknadom ako je ima: termin se vraća na svoje mesto, ako je ono još slobodno."""
    change, semester = locked(session, change_id)
    before, day = details(change), change.original_date

    session.delete(change)
    session.flush()
    collision = class_meets_event(session, semester, [day])
    if collision is not None:
        session.rollback()
        raise Conflict(f"Termin ne može da se vrati: {collision}. Prvo oslobodite taj termin.")
    session.add(ChangeLog(entity="occurrence_change", entity_id=change_id, action="restore", details=before))
    session.commit()
