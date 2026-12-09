from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.api.schemas import AllocationOut, PlacementOut, ScheduleOut, SemesterOut
from app.db import get_session
from app.models import (
    Allocation,
    ClassSession,
    Course,
    Placement,
    ScheduleStatus,
    ScheduleVersion,
    Semester,
    Teacher,
    Term,
)

router = APIRouter(tags=["semestri"])


@router.get("/semesters", response_model=list[SemesterOut])
def list_semesters(session: Session = Depends(get_session)):
    """Semestri, najnoviji prvi. U okviru godine zimski je pre letnjeg."""
    semesters = session.scalars(select(Semester)).all()
    return sorted(semesters, key=lambda s: (s.academic_year, s.term is Term.WINTER), reverse=True)


@router.get("/semesters/{semester_id}/allocations", response_model=list[AllocationOut])
def list_allocations(
    semester_id: int,
    teacher_id: int | None = None,
    course_id: int | None = None,
    session: Session = Depends(get_session),
):
    """Raspodela jednog semestra sa časovima, po predmetu pa po tipu nastave."""
    if session.get(Semester, semester_id) is None:
        raise HTTPException(status_code=404, detail="Semestar ne postoji.")

    query = (
        select(Allocation)
        .join(Allocation.course)
        .join(Allocation.teacher)
        .where(Allocation.semester_id == semester_id)
        .options(
            selectinload(Allocation.teacher),
            selectinload(Allocation.course).selectinload(Course.study_programs),
            selectinload(Allocation.class_sessions).selectinload(ClassSession.teacher),
            selectinload(Allocation.class_sessions).selectinload(ClassSession.student_groups),
        )
        # Predavanja pre vežbi: "lecture" je po abecedi posle "exercise", pa ide opadajuće.
        .order_by(Course.name, Course.id, Allocation.class_type.desc(), Teacher.last_name, Allocation.id)
    )
    if teacher_id is not None:
        query = query.where(Allocation.teacher_id == teacher_id)
    if course_id is not None:
        query = query.where(Allocation.course_id == course_id)
    return session.scalars(query).all()


@router.get("/semesters/{semester_id}/schedule", response_model=ScheduleOut)
def get_schedule(semester_id: int, session: Session = Depends(get_session)):
    """Konačna verzija rasporeda semestra. Bez nje je spisak smeštaja prazan."""
    semester = session.get(Semester, semester_id)
    if semester is None:
        raise HTTPException(status_code=404, detail="Semestar ne postoji.")

    version = session.scalars(
        select(ScheduleVersion).where(
            ScheduleVersion.semester_id == semester_id, ScheduleVersion.status == ScheduleStatus.FINAL
        )
    ).first()
    placements = []
    if version is not None:
        placements = session.scalars(
            select(Placement)
            .where(Placement.schedule_version_id == version.id)
            .options(
                selectinload(Placement.room),
                selectinload(Placement.class_session).options(
                    selectinload(ClassSession.teacher),
                    selectinload(ClassSession.student_groups),
                    selectinload(ClassSession.allocation).selectinload(Allocation.course),
                ),
            )
            .order_by(Placement.day, Placement.start_slot, Placement.id)
        ).all()

    return ScheduleOut(
        days=semester.days,
        first_slot_start=semester.first_slot_start,
        slots_per_day=semester.slots_per_day,
        slot_minutes=semester.slot_minutes,
        version=version,
        placements=[
            PlacementOut(
                id=p.id,
                day=p.day,
                start_slot=p.start_slot,
                duration_slots=p.class_session.duration_slots,
                class_type=p.class_session.allocation.class_type,
                course=p.class_session.allocation.course,
                teacher=p.class_session.teacher,
                room=p.room,
                student_groups=sorted(p.class_session.student_groups, key=lambda group: group.name),
            )
            for p in placements
        ],
    )
