"""Trajna pomeranja: čas od jedne nastavne nedelje do kraja semestra prelazi u drugi termin ili učionicu."""

import datetime

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app import audit
from app.api.errors import Conflict, get_or_404
from app.api.occupancy import calendar, class_conflicts
from app.api.placements import placement_out
from app.api.schemas import PlacementChangeCreate, PlacementChangeOut
from app.dated import Calendar, Occurrence, week_start
from app.db import get_session
from app.models import PlacementChange, Room, Semester

router = APIRouter(tags=["trajna pomeranja"])


def move_out(dated: Calendar, move: PlacementChange) -> PlacementChangeOut:
    placement = dated.placement_of(move.class_session_id)
    first = Occurrence(
        placement=placement,
        date=move.week_start + datetime.timedelta(days=move.day),
        start_slot=move.start_slot,
        room=move.room,
    )
    return PlacementChangeOut(id=move.id, week_start=move.week_start, placement=placement_out(placement, first))


def details(move: PlacementChange) -> dict:
    return {
        "class_session_id": move.class_session_id,
        "week_start": move.week_start.isoformat(),
        "day": move.day,
        "start_slot": move.start_slot,
        "room_id": move.room_id,
    }


def refuse_conflicts(session: Session, dated: Calendar, class_session_id: int, monday: datetime.date, what: str):
    conflicts = class_conflicts(session, dated, class_session_id, monday)
    if conflicts:
        # Izmena je do sada samo u sesiji i ne sme da stigne do baze.
        session.rollback()
        raise Conflict(f"{what} Čas bi se preklopio: {'; '.join(conflicts)}.")


@router.get("/semesters/{semester_id}/placement-changes", response_model=list[PlacementChangeOut])
def list_placement_changes(semester_id: int, session: Session = Depends(get_session)):
    """Trajna pomeranja semestra, po nedelji od koje važe."""
    semester = get_or_404(session, Semester, semester_id, "Semestar ne postoji.")
    dated = calendar(session, semester)
    return [move_out(dated, move) for move in dated.moves]


@router.post(
    "/semesters/{semester_id}/placement-changes",
    response_model=PlacementChangeOut,
    status_code=status.HTTP_201_CREATED,
)
def move_permanently(semester_id: int, data: PlacementChangeCreate, session: Session = Depends(get_session)):
    """Pomera čas od nedelje datog datuma do kraja semestra. Ranije nedelje ostaju kako su bile.

    Ako čas već ima trajno pomeranje od iste nedelje, ono se zamenjuje.
    """
    semester = session.get(Semester, semester_id, with_for_update=True)
    if semester is None:
        raise HTTPException(status_code=404, detail="Semestar ne postoji.")
    if not semester.started:
        raise Conflict("Semestar nije pokrenut, pa nema termine po datumima.")

    dated = calendar(session, semester)
    placement = dated.placement_of(data.class_session_id)
    if placement is None:
        raise HTTPException(status_code=422, detail="Čas nije u rasporedu ovog semestra.")
    monday = week_start(data.date)
    if monday not in dated.weeks_from(monday):
        raise HTTPException(status_code=422, detail="Datum mora da bude u nekoj nastavnoj nedelji semestra.")
    if data.day not in semester.days:
        raise HTTPException(status_code=422, detail="Dan nije radni dan semestra.")
    if data.start_slot + placement.class_session.duration_slots > semester.slots_per_day:
        raise HTTPException(status_code=422, detail="Čas ne staje u dan od izabranog slota.")
    room = session.get(Room, data.room_id)
    if room is None:
        raise HTTPException(status_code=422, detail="Učionica ne postoji.")

    move = next((m for m in dated.moves if m.class_session_id == data.class_session_id and m.week_start == monday), None)
    before = None if move is None else details(move)
    if move is None:
        move = PlacementChange(
            class_session=placement.class_session, class_session_id=data.class_session_id, week_start=monday
        )
        dated.moves.append(move)
    move.day, move.start_slot, move.room, move.room_id = data.day, data.start_slot, room, room.id
    refuse_conflicts(session, dated, data.class_session_id, monday, "Trajno pomeranje nije moguće.")

    session.add(move)
    session.flush()
    action = "create" if before is None else "update"
    log = details(move) if before is None else {"from": before, "to": details(move)}
    subject = audit.class_name(move.class_session)
    audit.record(session, "placement_change", move.id, action, log, subject=subject, semester=semester)
    session.commit()
    return move_out(calendar(session, semester), move)


@router.delete("/placement-changes/{move_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_placement_change(move_id: int, session: Session = Depends(get_session)):
    """Briše trajno pomeranje. Čas se od te nedelje vraća na prethodno pravilo, ako je tamo slobodno."""
    move = get_or_404(session, PlacementChange, move_id, "Trajno pomeranje ne postoji.")
    semester = session.get(Semester, move.class_session.allocation.semester_id, with_for_update=True)
    dated = calendar(session, semester)
    before, class_session_id, monday = details(move), move.class_session_id, move.week_start
    subject = audit.class_name(move.class_session)
    dated.moves[:] = [other for other in dated.moves if other.id != move.id]
    refuse_conflicts(session, dated, class_session_id, monday, "Trajno pomeranje ne može da se obriše.")

    session.delete(move)
    audit.record(session, "placement_change", move_id, "delete", before, subject=subject, semester=semester)
    session.commit()
