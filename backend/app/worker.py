"""Radnik za generisanje: poseban proces koji preuzima pokretanja iz baze, zove generator i upisuje verziju.

Pokreće se sa `python -m app.worker`. Radi samo jedan radnik i izvršava jedno pokretanje u jednom
trenutku, najstarije prvo. Dok generator radi, radnik ne drži transakciju ni brave: podatke semestra
čita kad preuzme pokretanje, a pre upisa proverava da i dalje važe.
"""

import datetime
import logging
import signal
import sys
import threading
import time
from collections.abc import Callable
from dataclasses import replace
from zoneinfo import ZoneInfo

from sqlalchemy import func, select, update
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, joinedload

from app import audit
from app.constraints.evaluator import Evaluation, evaluate_schedule, soft_kinds
from app.db import SessionLocal, engine
from app.generator import local
from app.generator.contract import Mode, ShouldStop, Solution, Solver, SolveSettings, Status, Unplaced
from app.generator.domain import LOCKED_OVERLAP
from app.models import (
    Allocation,
    ClassSession,
    GenerationRun,
    GenerationStatus,
    Placement,
    ScheduleOrigin,
    ScheduleVersion,
)
from app.scheduling.loading import load_placements, load_problem, spot_of
from app.scheduling.problem import Problem, Spot

log = logging.getLogger("app.worker")

GENERAL_ERROR = "Generisanje nije uspelo zbog greške na serveru."
INTERRUPTED = "Radnik je prekinut tokom generisanja. Pokrenite ponovo."
DATA_CHANGED = "Podaci su promenjeni tokom generisanja. Pokrenite ponovo."
HARD_VIOLATION = (
    "Ishod krši tvrdo ograničenje, pa verzija nije upisana. "
    "Ako su podaci menjani tokom generisanja, pokrenite ponovo."
)
UNSOLVABLE = "Raspored ne može da se napravi."
BASE_GONE = "Polazna verzija više ne postoji. Pokrenite ponovo sa drugom verzijom."
# Koliko časova poruka o nerešivom problemu navodi poimence.
NAMED_IN_MESSAGE = 5

# Savetodavna brava koju radnik drži dok radi, da ne bi radila dva.
LOCK_KEY = 4_171_700
# Koliko često radnik gleda da li ga čeka pokretanje i da li je tekuće prekinuto, u sekundama.
POLL_SECONDS = 1.0
# Koliko radnik čeka pre novog pokušaja kad baza nije dostupna ili šema još nije primenjena.
RETRY_SECONDS = 2.0

# Naziv verzije nosi vreme kakvo korisnik vidi na satu.
LOCAL_TIME = ZoneInfo("Europe/Belgrade")


def version_name(now: datetime.datetime) -> str:
    """Na primer „Generisana 30.12.2026. 14:05”."""
    local_now = now.astimezone(LOCAL_TIME)
    return f"Generisana {local_now.day}.{local_now.month}.{local_now.year}. {local_now:%H:%M}"


def solve_settings(stored: dict) -> SolveSettings:
    """Podešavanja generatora iz onoga što je upisano uz pokretanje."""
    return SolveSettings(
        time_limit_seconds=float(stored.get("time_limit_seconds", 60)),
        seed=int(stored.get("seed", 0)),
        mode=Mode(stored.get("mode", Mode.SCRATCH.value)),
        max_steps=stored.get("max_steps"),
    )


class BaseVersionGone(Exception):
    """Polazna verzija je obrisana pre nego što je pokretanje došlo na red."""


def with_base(session: Session, problem: Problem, run: GenerationRun, mode: Mode) -> tuple[Problem, dict[int, Spot]]:
    """Problem sa zaključanim i polaznim smeštajima polazne verzije, i svi njeni smeštaji radi poređenja.

    Zaključani smeštaji ostaju na mestu u oba režima. Ostali su polazni samo u režimu „doradi”.
    Bez polazne verzije se raspoređuju svi časovi.
    """
    base_id = run.settings.get("base_version_id")
    if base_id is None:
        return problem, {}
    base = session.get(ScheduleVersion, base_id)
    if base is None or base.semester_id != run.semester_id:
        raise BaseVersionGone
    placements = [placement for placement in load_placements(session, base) if placement.class_session_id in problem.class_by_id]
    locked = {placement.class_session_id: spot_of(placement) for placement in placements if placement.locked}
    initial = {placement.class_session_id: spot_of(placement) for placement in placements if not placement.locked}
    based = replace(problem, locked=locked, initial=initial if mode is Mode.IMPROVE else {})
    return based, locked | initial


def claim(session: Session) -> GenerationRun | None:
    """Preuzima najstarije pokretanje koje čeka i označava ga kao pokretanje u toku."""
    run = session.scalars(
        select(GenerationRun)
        .where(GenerationRun.status == GenerationStatus.QUEUED)
        .order_by(GenerationRun.created_at, GenerationRun.id)
        .limit(1)
        .with_for_update(skip_locked=True)
    ).first()
    if run is not None:
        run.status = GenerationStatus.RUNNING
        run.started_at = func.now()
    session.commit()
    return run


def locked_run(session: Session, run_id: int) -> GenerationRun | None:
    """Pokretanje sa zaključanim redom i svežim podacima, ili ništa ako je obrisano."""
    return session.scalars(
        select(GenerationRun)
        .where(GenerationRun.id == run_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    ).first()


def fail(session: Session, run_id: int, message: str) -> None:
    """Označava pokretanje kao neuspelo, ako je i dalje u toku. Prekinuto ili obrisano ostaje kako jeste."""
    run = locked_run(session, run_id)
    if run is not None and run.status is GenerationStatus.RUNNING:
        run.status = GenerationStatus.FAILED
        run.error_message = message
        run.finished_at = func.now()
    session.commit()


def stop_watch(
    session: Session,
    run_id: int,
    stopping: Callable[[], bool],
    poll_seconds: float,
    clock: Callable[[], float] = time.monotonic,
) -> ShouldStop:
    """Funkcija koju generator poziva na svakom koraku. Stanje pokretanja čita najviše jednom u `poll_seconds`."""
    checked = clock()
    stop = False

    def should_stop() -> bool:
        nonlocal checked, stop
        if stop or stopping():
            return True
        now = clock()
        if now - checked < poll_seconds:
            return False
        checked = now
        status = session.scalar(select(GenerationRun.status).where(GenerationRun.id == run_id))
        session.commit()
        # Prekid upisuje stanje „prekinuto”. Obrisano pokretanje nema stanje.
        stop = status is not GenerationStatus.RUNNING
        return stop

    return should_stop


def class_names(session: Session, class_ids: list[int]) -> dict[int, str]:
    """Nazivi časova za korisnika, na primer „Kompajleri, predavanja, Petrović”."""
    class_sessions = session.scalars(
        select(ClassSession)
        .where(ClassSession.id.in_(class_ids))
        .options(joinedload(ClassSession.allocation).joinedload(Allocation.course), joinedload(ClassSession.teacher))
    )
    return {class_session.id: audit.class_name(class_session) for class_session in class_sessions}


def named(session: Session, unplaced: list[Unplaced]) -> list[dict]:
    """Neraspoređeni časovi sa nazivom i razlogom. Naziv se čuva, da ostane čitljiv i kad se čas obriše."""
    names = class_names(session, [item.class_id for item in unplaced])
    return [
        {
            "class_session_id": item.class_id,
            "name": names.get(item.class_id, f"čas #{item.class_id}"),
            "reason": item.reason,
        }
        for item in unplaced
    ]


def overlapping_locked(problem: Problem, class_id: int) -> list[int]:
    """Zaključani časovi koji su u isto vreme kad i dati, a dele nastavnika, grupu ili učionicu."""
    cls, spot = problem.class_by_id[class_id], problem.locked[class_id]
    found = []
    for other_id, other_spot in sorted(problem.locked.items()):
        other = problem.class_by_id[other_id]
        apart = spot.start_slot + cls.duration <= other_spot.start_slot or other_spot.start_slot + other.duration <= spot.start_slot
        if other_id == class_id or other_spot.day != spot.day or apart:
            continue
        same_room = other_spot.room_id == spot.room_id and not problem.room_by_id[spot.room_id].is_online
        if same_room or other.teacher_id == cls.teacher_id or set(other.group_ids) & set(cls.group_ids):
            found.append(other_id)
    return found


def explained(session: Session, problem: Problem, unplaced: list[Unplaced]) -> list[Unplaced]:
    """Uz zaključani smeštaj u konfliktu navodi sa kojim se zaključanim časom preklapa."""
    clashes = {
        item.class_id: overlapping_locked(problem, item.class_id)
        for item in unplaced
        if item.reason == LOCKED_OVERLAP and item.class_id in problem.locked
    }
    names = class_names(session, [class_id for others in clashes.values() for class_id in others])
    return [
        Unplaced(item.class_id, f"{LOCKED_OVERLAP.rstrip('.')}: {'; '.join(names[other] for other in clashes[item.class_id])}")
        if clashes.get(item.class_id)
        else item
        for item in unplaced
    ]


def unsolvable_message(unplaced: list[dict]) -> str:
    """Poruka koja navodi časove bez mogućeg mesta i razlog za svaki."""
    parts = [f"{item['name']}: {item['reason']}" for item in unplaced[:NAMED_IN_MESSAGE]]
    more = len(unplaced) - len(parts)
    if more > 0:
        parts.append(f"i još {more}")
    return " ".join([UNSOLVABLE, *(part if part.endswith(".") else f"{part}." for part in parts)])


def base_result(fresh: Problem, base: dict[int, Spot]) -> dict | None:
    """Ocena polazne verzije istim podacima i težinama kojima se ocenjuje ishod, radi poređenja."""
    if not base:
        return None
    known = {class_id: spot for class_id, spot in base.items() if class_id in fresh.class_by_id and spot.room_id in fresh.room_by_id}
    evaluation = evaluate_schedule(fresh, known)
    return {"placed": len(known), "score": evaluation.score, "hard_violations": evaluation.hard_violations}


def data_changed(snapshot: Problem, fresh: Problem, solution: Solution) -> bool:
    """Da li ishod više ne odgovara podacima: časovi nisu isti ili učionica iz ishoda više ne postoji."""
    before = {cls.id: cls.duration for cls in snapshot.classes}
    after = {cls.id: cls.duration for cls in fresh.classes}
    return before != after or any(spot.room_id not in fresh.room_by_id for spot in solution.placements.values())


def result_of(
    problem: Problem, solution: Solution, unplaced: list[dict], evaluation: Evaluation, locked: int, base: dict | None
) -> dict:
    """Ishod kakav se čuva uz pokretanje. Ocena je ona u trenutku upisa verzije."""
    # Meko pravilo koje raspored ne krši stoji u ishodu sa nulom.
    rules = {kind: {"penalty": 0, "units": 0} for kind in sorted(soft_kinds(problem))}
    for rule in sorted(evaluation.by_rule(), key=lambda rule: rule.kind):
        rules[rule.kind] = {"penalty": rule.penalty, "units": rule.units}
    return {
        "outcome": solution.status.value,
        "placed": len(solution.placements),
        # Koliko smeštaja je ostalo zaključano na mestu iz polazne verzije.
        "locked": locked,
        # Polazna verzija, ocenjena kad i ishod. Nema je bez polazne verzije.
        "base": base,
        "unplaced": unplaced,
        "score": evaluation.score,
        "hard_violations": evaluation.hard_violations,
        # Po vrsti prekršaja: zbir kazne i broj jedinica koje pravilo broji.
        "rules": rules,
    }


def finish(session: Session, run_id: int, snapshot: Problem, solution: Solution, base: dict[int, Spot] | None = None) -> None:
    """Priprema upis ishoda, bez potvrde transakcije.

    Verzija i stanje „završeno” idu u istu transakciju, posle provere da pokretanje i dalje traje.
    """
    run = locked_run(session, run_id)
    if run is None or run.status is not GenerationStatus.RUNNING:
        # Prekinuto ili obrisano dok je generator radio. Ishod se odbacuje.
        return

    def failed(message: str) -> None:
        run.status = GenerationStatus.FAILED
        run.error_message = message
        run.finished_at = func.now()

    unplaced = named(session, explained(session, snapshot, solution.unplaced))
    if solution.status is Status.UNSOLVABLE:
        return failed(unsolvable_message(unplaced))

    semester = run.semester
    fresh = load_problem(session, semester)
    if data_changed(snapshot, fresh, solution):
        return failed(DATA_CHANGED)
    evaluation = evaluate_schedule(fresh, solution.placements)
    if evaluation.hard_violations:
        log.error("Pokretanje %s: ishod ima %s tvrdih prekršaja.", run_id, evaluation.hard_violations)
        return failed(HARD_VIOLATION)

    version = ScheduleVersion(
        semester_id=semester.id,
        name=version_name(datetime.datetime.now(datetime.UTC)),
        origin=ScheduleOrigin.GENERATED,
        created_by=run.requested_by,
    )
    version.placements = [
        Placement(
            class_session_id=class_id,
            room_id=spot.room_id,
            day=spot.day,
            start_slot=spot.start_slot,
            # Zaključavanja polazne verzije se prenose u novu.
            locked=class_id in snapshot.locked,
        )
        for class_id, spot in sorted(solution.placements.items())
    ]
    session.add(version)
    session.flush()

    run.status = GenerationStatus.DONE
    run.finished_at = func.now()
    run.schedule_version = version
    run.result = result_of(fresh, solution, unplaced, evaluation, len(snapshot.locked), base_result(fresh, base or {}))
    audit.record(
        session,
        "schedule_version",
        version.id,
        "generate",
        {"generation_run_id": run.id, "placed": len(solution.placements), "unplaced": len(unplaced)},
        subject=version.name,
        semester=semester,
    )


def process_next(
    session: Session,
    solver: Solver = local.solve,
    *,
    stopping: Callable[[], bool] = lambda: False,
    poll_seconds: float = POLL_SECONDS,
) -> bool:
    """Izvršava najstarije pokretanje koje čeka. Vraća da li je nekog bilo."""
    run = claim(session)
    if run is None:
        return False
    run_id = run.id
    log.info("Pokretanje %s: počinje.", run_id)

    try:
        settings = solve_settings(run.settings)
        snapshot, base = with_base(session, load_problem(session, run.semester), run, settings.mode)
        # Generator radi bez otvorene transakcije.
        session.commit()
        solution = solver(snapshot, settings, stop_watch(session, run_id, stopping, poll_seconds))
    except BaseVersionGone:
        session.rollback()
        fail(session, run_id, BASE_GONE)
        return True
    except Exception:
        log.exception("Pokretanje %s: greška u generatoru.", run_id)
        session.rollback()
        fail(session, run_id, GENERAL_ERROR)
        return True

    if stopping():
        fail(session, run_id, INTERRUPTED)
        return True

    try:
        # Greška pri upisu poništava samo upis, pa pokretanje može da se označi kao neuspelo.
        with session.begin_nested():
            finish(session, run_id, snapshot, solution, base)
        session.commit()
    except Exception:
        log.exception("Pokretanje %s: greška pri upisu ishoda.", run_id)
        fail(session, run_id, GENERAL_ERROR)
    log.info("Pokretanje %s: gotovo.", run_id)
    return True


def sweep(session: Session) -> int:
    """Pokretanja koja je prethodni radnik ostavio „u toku” označava kao neuspela. Vraća koliko ih je bilo."""
    found = session.execute(
        update(GenerationRun)
        .where(GenerationRun.status == GenerationStatus.RUNNING)
        .values(status=GenerationStatus.FAILED, error_message=INTERRUPTED, finished_at=func.now())
    ).rowcount
    session.commit()
    return found


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    stop = threading.Event()
    for signal_number in (signal.SIGTERM, signal.SIGINT):
        signal.signal(signal_number, lambda *_: stop.set())

    while not stop.is_set():
        try:
            # Brava važi dok je ova veza otvorena, pa je veza otvorena dok radnik radi.
            with engine.connect().execution_options(isolation_level="AUTOCOMMIT") as lock_connection:
                if not lock_connection.scalar(select(func.pg_try_advisory_lock(LOCK_KEY))):
                    log.error("Drugi radnik već radi. Ovaj se gasi.")
                    sys.exit(1)
                with SessionLocal() as session:
                    abandoned = sweep(session)
                if abandoned:
                    log.warning("Prekinutih pokretanja označenih kao neuspela: %s.", abandoned)
                log.info("Radnik čeka pokretanja.")
                while not stop.is_set():
                    with SessionLocal() as session:
                        worked = process_next(session, stopping=stop.is_set)
                    if not worked:
                        stop.wait(POLL_SECONDS)
        except SQLAlchemyError:
            # Baza nije dostupna ili migracije još nisu primenjene.
            log.warning("Baza nije spremna. Novi pokušaj za %s s.", RETRY_SECONDS, exc_info=True)
            stop.wait(RETRY_SECONDS)
    log.info("Radnik se gasi.")


if __name__ == "__main__":
    main()
