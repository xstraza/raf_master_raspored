"""Ručno pomeranje časa u drugi termin i učionicu iste verzije rasporeda, i zaključavanje smeštaja."""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import or_, select
from sqlalchemy.orm import Session, selectinload

from app import audit
from app.api.errors import Conflict, get_or_404
from app.api.schemas import PlacementLock, PlacementMove, PlacementOut
from app.dated import Occurrence
from app.db import get_session
from app.models import (
    Allocation,
    ClassSession,
    Course,
    Placement,
    Room,
    ScheduleStatus,
    ScheduleVersion,
    StudentGroup,
)
from app.models.semester import class_session_student_groups

router = APIRouter(tags=["raspored"])

# Sve što mreža rasporeda prikazuje za jedan čas.
PLACEMENT_DETAILS = (
    selectinload(Placement.room),
    selectinload(Placement.class_session).options(
        selectinload(ClassSession.teacher),
        selectinload(ClassSession.student_groups).selectinload(StudentGroup.study_program),
        selectinload(ClassSession.allocation).selectinload(Allocation.course).selectinload(Course.study_programs),
    ),
)


def placement_out(placement: Placement, occurrence: Occurrence | None = None) -> PlacementOut:
    """Smeštaj u tipskoj nedelji ili, uz termin, na određeni datum."""
    class_session = placement.class_session
    makeup_of = None if occurrence is None else occurrence.makeup_of
    return PlacementOut(
        # Nadoknada nema svoj smeštaj. Negativan id izmene termina je razlikuje od redovnog termina istog časa.
        id=placement.id if makeup_of is None else -makeup_of.id,
        change_id=None if makeup_of is None else makeup_of.id,
        original_date=None if makeup_of is None else makeup_of.original_date,
        class_session_id=class_session.id,
        day=placement.day if occurrence is None else occurrence.date.weekday(),
        start_slot=placement.start_slot if occurrence is None else occurrence.start_slot,
        duration_slots=class_session.duration_slots,
        date=None if occurrence is None else occurrence.date,
        class_type=class_session.allocation.class_type,
        course=class_session.allocation.course,
        teacher=class_session.teacher,
        room=placement.room if occurrence is None else occurrence.room,
        student_groups=sorted(class_session.student_groups, key=lambda group: group.name),
        locked=placement.locked,
    )


def find_overlap(session: Session, placement: Placement, day: int, start_slot: int, room_id: int) -> Placement | None:
    """Drugi čas iste verzije koji bi u novom terminu delio nastavnika, grupu ili učionicu sa ovim."""
    moved = placement.class_session
    end_slot = start_slot + moved.duration_slots
    shares_group = ClassSession.id.in_(
        select(class_session_student_groups.c.class_session_id).where(
            class_session_student_groups.c.student_group_id.in_([group.id for group in moved.student_groups])
        )
    )
    return session.scalars(
        select(Placement)
        .join(Placement.class_session)
        .where(
            Placement.schedule_version_id == placement.schedule_version_id,
            Placement.id != placement.id,
            Placement.day == day,
            Placement.start_slot < end_slot,
            Placement.start_slot + ClassSession.duration_slots > start_slot,
            or_(Placement.room_id == room_id, ClassSession.teacher_id == moved.teacher_id, shares_group),
        )
        .order_by(Placement.start_slot, Placement.id)
        .options(*PLACEMENT_DETAILS)
    ).first()


@router.patch("/placements/{placement_id}", response_model=PlacementOut)
def move_placement(placement_id: int, data: PlacementMove, session: Session = Depends(get_session)):
    """Pomera čas u drugi termin i, ako je zadata, u drugu učionicu. Zauzet termin se odbija."""
    placement = get_or_404(session, Placement, placement_id, "Smeštaj ne postoji.")
    # Zaključava verziju, da dva istovremena pomeranja ne bi zauzela isti termin.
    version = session.get(ScheduleVersion, placement.schedule_version_id, with_for_update=True)
    semester = version.semester
    duration = placement.class_session.duration_slots

    if semester.started and version.status is ScheduleStatus.FINAL:
        raise Conflict("Semestar je pokrenut, pa se tipska nedelja više ne menja.")
    if placement.locked:
        raise Conflict("Čas je zaključan. Otključajte ga pre pomeranja.")

    if data.day not in semester.days:
        raise HTTPException(status_code=422, detail="Dan nije radni dan semestra.")
    if data.start_slot + duration > semester.slots_per_day:
        raise HTTPException(status_code=422, detail="Čas ne staje u dan od izabranog slota.")

    room = placement.room if data.room_id is None else session.get(Room, data.room_id)
    if room is None:
        raise HTTPException(status_code=422, detail="Učionica ne postoji.")
    room_id = room.id

    overlap = find_overlap(session, placement, data.day, data.start_slot, room_id)
    if overlap is not None:
        name = overlap.class_session.allocation.course.name
        raise Conflict(f"Termin je zauzet. Preklapa se sa časom „{name}”.")

    before = {"day": placement.day, "start_slot": placement.start_slot, "room_id": placement.room_id}
    placement.day, placement.start_slot, placement.room = data.day, data.start_slot, room
    changes = {"from": before, "to": {"day": data.day, "start_slot": data.start_slot, "room_id": room_id}}
    subject = audit.class_name(placement.class_session)
    audit.record(session, "placement", placement.id, "move", changes, subject=subject, semester=semester)
    session.commit()
    return placement_out(placement)


@router.patch("/placements/{placement_id}/lock", response_model=PlacementOut)
def lock_placement(placement_id: int, data: PlacementLock, session: Session = Depends(get_session)):
    """Zaključava ili otključava smeštaj. Zaključan ostaje gde jeste i pri generisanju i pri ručnom pomeranju."""
    placement = get_or_404(session, Placement, placement_id, "Smeštaj ne postoji.")
    version = session.get(ScheduleVersion, placement.schedule_version_id, with_for_update=True)
    semester = version.semester
    if semester.started and version.status is ScheduleStatus.FINAL:
        raise Conflict("Semestar je pokrenut, pa se tipska nedelja više ne menja.")

    if placement.locked != data.locked:
        placement.locked = data.locked
        subject = audit.class_name(placement.class_session)
        where = {"day": placement.day, "start_slot": placement.start_slot, "room_id": placement.room_id}
        audit.record(session, "placement", placement.id, "lock" if data.locked else "unlock", where, subject=subject, semester=semester)
    session.commit()
    return placement_out(placement)
