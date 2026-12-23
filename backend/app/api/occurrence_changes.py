"""Izmene termina: otkazivanje jednog termina časa u pokrenutom semestru."""

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.api.errors import Conflict, get_or_404
from app.api.occupancy import calendar, class_meets_event
from app.api.placements import placement_out
from app.api.schemas import OccurrenceCancel, OccurrenceChangeOut
from app.dated import Calendar, Occurrence, week_start
from app.db import get_session
from app.models import ChangeLog, OccurrenceChange, Semester

router = APIRouter(tags=["izmene termina"])

NOT_FOUND = "Izmena termina ne postoji."


def original(dated: Calendar, change: OccurrenceChange) -> Occurrence:
    """Otkazan termin, kakav je bio u svojoj nedelji. Ako je dan u međuvremenu postao neradan, na prvobitnom datumu."""
    placement = next(p for p in dated.placements if p.class_session_id == change.class_session_id)
    regular = dated.regular(placement, change.week_start)
    if regular is not None:
        return regular
    return Occurrence(placement=placement, date=change.original_date, start_slot=placement.start_slot, room=placement.room)


def change_out(dated: Calendar, change: OccurrenceChange) -> OccurrenceChangeOut:
    occurrence = original(dated, change)
    return OccurrenceChangeOut(
        id=change.id, reason=change.reason, original=placement_out(occurrence.placement, occurrence)
    )


def details(change: OccurrenceChange) -> dict:
    return {
        "class_session_id": change.class_session_id,
        "original_date": change.original_date.isoformat(),
        "reason": change.reason,
    }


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
        class_session_id=placement.class_session_id, week_start=monday, original_date=data.date, reason=data.reason
    )
    session.add(change)
    session.flush()
    session.add(ChangeLog(entity="occurrence_change", entity_id=change.id, action="cancel", details=details(change)))
    session.commit()
    return OccurrenceChangeOut(id=change.id, reason=change.reason, original=placement_out(placement, regular))


@router.delete("/occurrence-changes/{change_id}", status_code=status.HTTP_204_NO_CONTENT)
def restore_occurrence(change_id: int, session: Session = Depends(get_session)):
    """Poništava otkazivanje: termin se vraća na svoje mesto, ako ga u međuvremenu nije zauzeo događaj."""
    change = get_or_404(session, OccurrenceChange, change_id, NOT_FOUND)
    semester = session.get(Semester, change.class_session.allocation.semester_id, with_for_update=True)
    before, day = details(change), change.original_date

    session.delete(change)
    session.flush()
    collision = class_meets_event(session, semester, [day])
    if collision is not None:
        session.rollback()
        raise Conflict(f"Termin ne može da se vrati: {collision}. Prvo pomerite ili obrišite događaj.")
    session.add(ChangeLog(entity="occurrence_change", entity_id=change_id, action="restore", details=before))
    session.commit()
