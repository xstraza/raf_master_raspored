"""Čitanje opisa problema i rasporeda iz baze."""

from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload, selectinload

from app.constraints import with_defaults
from app.models import Allocation, ClassSession, Constraint, Placement, Room, ScheduleVersion, Semester
from app.scheduling.problem import ClassSpec, ConstraintSpec, Problem, RoomSpec, Spot


def class_spec(class_session: ClassSession) -> ClassSpec:
    sizes = [group.size for group in class_session.student_groups]
    return ClassSpec(
        id=class_session.id,
        teacher_id=class_session.teacher_id,
        group_ids=tuple(group.id for group in class_session.student_groups),
        duration=class_session.duration_slots,
        size=None if None in sizes else sum(sizes),
        required_room_type=class_session.required_room_type,
        required_equipment=frozenset(class_session.required_equipment),
        course_id=class_session.allocation.course_id,
        class_type=class_session.allocation.class_type.value,
    )


def load_problem(session: Session, semester: Semester) -> Problem:
    """Sve što raspoređivanje semestra treba da zna: mreža, učionice, časovi i ograničenja."""
    class_sessions = session.scalars(
        select(ClassSession)
        .join(ClassSession.allocation)
        .where(Allocation.semester_id == semester.id)
        .options(selectinload(ClassSession.student_groups), joinedload(ClassSession.allocation))
        .order_by(ClassSession.id)
    ).all()
    rooms = session.scalars(select(Room).order_by(Room.id)).all()
    constraints = session.scalars(
        select(Constraint).where(Constraint.semester_id == semester.id).order_by(Constraint.id)
    ).all()
    return Problem(
        days=tuple(semester.days),
        slots_per_day=semester.slots_per_day,
        rooms=tuple(
            RoomSpec(id=room.id, capacity=room.capacity, room_type=room.room_type, equipment=frozenset(room.equipment))
            for room in rooms
        ),
        classes=tuple(class_spec(class_session) for class_session in class_sessions),
        # Pravilo za ceo raspored bez primerka važi u početnom obliku.
        constraints=with_defaults(
            ConstraintSpec(id=row.id, type=row.type, parameters=row.parameters, weight=row.weight, is_hard=row.is_hard)
            for row in constraints
        ),
    )


def load_placements(session: Session, version: ScheduleVersion) -> list[Placement]:
    """Smeštaji verzije, redom kojim ih raspored prikazuje."""
    return list(
        session.scalars(
            select(Placement)
            .where(Placement.schedule_version_id == version.id)
            .order_by(Placement.day, Placement.start_slot, Placement.id)
        )
    )


def spot_of(placement: Placement) -> Spot:
    return Spot(placement.day, placement.start_slot, placement.room_id)
