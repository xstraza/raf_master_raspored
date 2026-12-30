"""Pokretanja generisanja: zahtev, pregled i prekid. Izvršava ih radnik (app.worker)."""

import random

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app import audit
from app.api.availability import teachers_with_errors
from app.api.errors import Conflict, count, get_or_404
from app.api.schemas import GenerationRunIn, GenerationRunOut, GenerationRunsOut
from app.config import settings
from app.db import get_session
from app.models import Allocation, ClassSession, GenerationRun, GenerationStatus, Room, ScheduleVersion, Semester

router = APIRouter(tags=["generisanje"])

MAX_SEED = 2**31 - 1
# Koliko pokretanja spisak vraća, najnovija prva.
LISTED = 100
ACTIVE = (GenerationStatus.QUEUED, GenerationStatus.RUNNING)
# Koliko nastavnika poruka o grešci provere izvodljivosti navodi poimence.
NAMED_TEACHERS = 5


def infeasible_message(teachers: list[str]) -> str:
    """Poruka koja navodi nastavnike sa greškom provere izvodljivosti."""
    named = ", ".join(teachers[:NAMED_TEACHERS])
    more = len(teachers) - NAMED_TEACHERS
    listed = f"{named} i još {more}" if more > 0 else named
    return (
        f"Dostupnost ne ostavlja mesta za časove ovih nastavnika: {listed}. "
        "Ispravite dostupnost na stranici „Dostupnost”, pa pokrenite ponovo."
    )


@router.post(
    "/semesters/{semester_id}/generation-runs", response_model=GenerationRunOut, status_code=status.HTTP_201_CREATED
)
def request_generation(semester_id: int, data: GenerationRunIn, session: Session = Depends(get_session)):
    """Stavlja pokretanje u red. Radnik ih izvršava jedno po jedno, najstarije prvo."""
    semester = get_or_404(session, Semester, semester_id, "Semestar ne postoji.")
    if semester.started:
        raise Conflict("Semestar je pokrenut, pa se za njega više ne generiše raspored.")
    classes = count(session, ClassSession, ClassSession.allocation.has(Allocation.semester_id == semester_id))
    if classes == 0:
        raise Conflict("Semestar nema časove koje bi generator rasporedio.")
    if count(session, Room) == 0:
        raise Conflict("Nema učionica u koje bi generator rasporedio časove.")
    if count(session, GenerationRun, GenerationRun.status == GenerationStatus.QUEUED) >= settings.generation_queue_limit:
        raise Conflict("Previše pokretanja već čeka. Sačekajte da se neko završi ili ga prekinite.")
    blocked = teachers_with_errors(session, semester_id)
    if blocked:
        raise Conflict(infeasible_message(blocked))
    base = None
    if data.base_version_id is not None:
        base = session.get(ScheduleVersion, data.base_version_id)
        if base is None or base.semester_id != semester_id:
            raise HTTPException(status_code=404, detail="Verzija rasporeda ne postoji.")

    run = GenerationRun(
        semester=semester,
        requested_by=session.info.get(audit.USER_ID),
        settings={
            "time_limit_seconds": data.time_limit_seconds,
            "seed": random.SystemRandom().randint(0, MAX_SEED) if data.seed is None else data.seed,
            "max_steps": data.max_steps,
            "mode": data.mode,
            "base_version_id": None if base is None else base.id,
            # Naziv se čuva, da pokretanje ostane čitljivo i kad se verzija preimenuje ili obriše.
            "base_version_name": None if base is None else base.name,
        },
    )
    session.add(run)
    session.flush()
    requested = {key: run.settings[key] for key in ("time_limit_seconds", "seed", "max_steps")}
    if base is not None:
        requested |= {"mode": data.mode, "base_version": base.name}
    audit.record(session, "generation_run", run.id, "request", requested, semester=semester)
    session.commit()
    return run


@router.get("/semesters/{semester_id}/generation-runs", response_model=GenerationRunsOut)
def list_generation_runs(semester_id: int, session: Session = Depends(get_session)):
    """Pokretanja semestra, najnovija prva, i vreme servera."""
    get_or_404(session, Semester, semester_id, "Semestar ne postoji.")
    runs = session.scalars(
        select(GenerationRun)
        .where(GenerationRun.semester_id == semester_id)
        .options(selectinload(GenerationRun.schedule_version))
        .order_by(GenerationRun.created_at.desc(), GenerationRun.id.desc())
        .limit(LISTED)
    ).all()
    return GenerationRunsOut(now=session.scalar(select(func.clock_timestamp())), runs=runs)


@router.get("/generation-runs/{run_id}", response_model=GenerationRunOut)
def get_generation_run(run_id: int, session: Session = Depends(get_session)):
    return get_or_404(session, GenerationRun, run_id, "Pokretanje ne postoji.")


@router.post("/generation-runs/{run_id}/cancel", response_model=GenerationRunOut)
def cancel_generation(run_id: int, session: Session = Depends(get_session)):
    """Prekida pokretanje koje čeka ili traje. Radnik to vidi u roku od sekunde i ne upisuje verziju."""
    get_or_404(session, GenerationRun, run_id, "Pokretanje ne postoji.")
    # Red se zaključava, da prekid i upis ishoda ne bi prošli oba.
    run = session.scalars(
        select(GenerationRun)
        .where(GenerationRun.id == run_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    ).one()
    if run.status not in ACTIVE:
        raise Conflict("Pokretanje je već završeno, pa ne može da se prekine.")
    was = run.status
    run.status = GenerationStatus.CANCELLED
    run.finished_at = func.now()
    audit.record(session, "generation_run", run.id, "cancel", {"status": was}, semester=run.semester)
    session.commit()
    session.refresh(run)
    return run
