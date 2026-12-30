import datetime

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app import audit
from app.api.errors import Conflict, get_or_404
from app.api.events import event_out
from app.api.occupancy import (
    calendar,
    events_between,
    final_version,
    occurrence_changes,
    placement_changes,
    placements_of,
)
from app.api.occurrence_changes import change_out
from app.api.placement_changes import move_out
from app.api.placements import placement_out, unplaced_of
from app.api.schemas import AllocationOut, ScheduleOut, ScheduleVersionRow, SemesterOut, SemesterStart, WeekDayOut, WeekOut
from app.config import settings
from app.dated import in_semester, non_teaching_label, week_start
from app.db import get_session
from app.limits import rate_limit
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


@router.get("/semesters/{semester_id}/schedule-versions", response_model=list[ScheduleVersionRow])
def list_schedule_versions(semester_id: int, session: Session = Depends(get_session)):
    """Verzije rasporeda semestra: konačna prva, zatim najnovije."""
    get_or_404(session, Semester, semester_id, "Semestar ne postoji.")
    count = (
        select(func.count())
        .where(Placement.schedule_version_id == ScheduleVersion.id)
        .correlate(ScheduleVersion)
        .scalar_subquery()
    )
    rows = session.execute(
        select(ScheduleVersion, count)
        .where(ScheduleVersion.semester_id == semester_id)
        .order_by(
            (ScheduleVersion.status == ScheduleStatus.FINAL).desc(),
            ScheduleVersion.created_at.desc(),
            ScheduleVersion.id.desc(),
        )
    ).all()
    return [
        ScheduleVersionRow(
            id=version.id,
            name=version.name,
            status=version.status,
            origin=version.origin,
            created_at=version.created_at,
            placements=placements,
        )
        for version, placements in rows
    ]


# Prikaz rasporeda je zahtev koji će biti dostupan i čitaocima, pa mu je učestalost ograničena.
schedule_limit = rate_limit("schedule", lambda: settings.schedule_rate_limit)


@router.get("/semesters/{semester_id}/schedule", response_model=ScheduleOut, dependencies=[Depends(schedule_limit)])
def get_schedule(
    semester_id: int,
    week: datetime.date | None = None,
    version_id: int | None = None,
    session: Session = Depends(get_session),
):
    """Verzija rasporeda semestra. Bez `version_id` je to konačna, a bez nje je spisak smeštaja prazan.

    `week` je bilo koji dan nedelje koja se traži. Tada odgovor sadrži termine koji se
    te nedelje održavaju, sa datumima. Bez nje je odgovor tipska nedelja. Po datumima se
    gleda samo konačna verzija.
    """
    semester = session.get(Semester, semester_id)
    if semester is None:
        raise HTTPException(status_code=404, detail="Semestar ne postoji.")
    if week is not None and not semester.started:
        raise Conflict("Semestar nije pokrenut, pa raspored nema datume.")

    if version_id is None:
        version = final_version(session, semester_id)
    else:
        version = session.get(ScheduleVersion, version_id)
        if version is None or version.semester_id != semester_id:
            raise HTTPException(status_code=404, detail="Verzija rasporeda ne postoji.")
        if week is not None and version.status is not ScheduleStatus.FINAL:
            raise Conflict("Po datumima se prikazuje samo konačna verzija.")
    placements = placements_of(session, version)

    grid = dict(
        days=semester.days,
        first_slot_start=semester.first_slot_start,
        slots_per_day=semester.slots_per_day,
        slot_minutes=semester.slot_minutes,
        version=version,
    )
    if week is None:
        return ScheduleOut(
            **grid, placements=[placement_out(p) for p in placements], unplaced=unplaced_of(session, version)
        )

    monday = week_start(week)
    dated = calendar(session, semester)
    dates = [(day, monday + datetime.timedelta(days=day)) for day in semester.days]
    return ScheduleOut(
        **grid,
        week=WeekOut(
            start=monday,
            days=[
                WeekDayOut(
                    day=day,
                    date=date,
                    in_semester=in_semester(semester, date),
                    non_teaching=non_teaching_label(semester, date),
                )
                for day, date in dates
            ],
        ),
        placements=[placement_out(o.placement, o) for o in dated.week(monday)],
        events=[
            event_out(event)
            for event in events_between(session, semester.id, monday, monday + datetime.timedelta(days=6))
        ],
        pending=[
            change_out(dated, change) for change in dated.changes if change.new_date is None and not change.no_makeup
        ],
        permanent=[move_out(dated, move) for move in dated.moves],
    )


def dated_data(session: Session, semester: Semester) -> str:
    """Šta semestar ima vezano za datume, za poruku, ili prazno ako nema ništa."""
    found = [
        ("neradni periodi", len(semester.non_teaching_periods)),
        ("događaji", len(semester.events)),
        ("izmene termina", len(occurrence_changes(session, semester.id))),
        ("trajna pomeranja", len(placement_changes(session, semester.id))),
    ]
    return ", ".join(f"{name} ({number})" for name, number in found if number)


@router.post("/semesters/{semester_id}/start", response_model=SemesterOut)
def start_semester(semester_id: int, data: SemesterStart, session: Session = Depends(get_session)):
    """Pokreće semestar: konačna verzija od sada važi po datumima, od prvog do poslednjeg dana nastave."""
    semester = get_or_404(session, Semester, semester_id, "Semestar ne postoji.")
    if semester.started:
        raise Conflict("Semestar je već pokrenut.")
    if data.start_date > data.end_date:
        raise HTTPException(status_code=422, detail="Prvi dan nastave mora da bude pre poslednjeg.")
    if final_version(session, semester_id) is None:
        raise HTTPException(status_code=422, detail="Semestar nema konačnu verziju rasporeda.")

    semester.start_date, semester.end_date = data.start_date, data.end_date
    dates = {"start_date": data.start_date.isoformat(), "end_date": data.end_date.isoformat()}
    audit.record(session, "semester", semester.id, "start", dates, semester=semester)
    session.commit()
    return semester


@router.delete("/semesters/{semester_id}/start", response_model=SemesterOut)
def stop_semester(semester_id: int, session: Session = Depends(get_session)):
    """Poništava pokretanje. Tipska nedelja se ponovo može menjati."""
    semester = get_or_404(session, Semester, semester_id, "Semestar ne postoji.")
    if not semester.started:
        raise Conflict("Semestar nije pokrenut.")
    dated = dated_data(session, semester)
    if dated:
        raise Conflict(f"Pokretanje ne može da se poništi dok semestar ima podatke vezane za datume: {dated}.")

    before = {"start_date": semester.start_date.isoformat(), "end_date": semester.end_date.isoformat()}
    semester.start_date, semester.end_date = None, None
    audit.record(session, "semester", semester.id, "stop", before, semester=semester)
    session.commit()
    return semester
