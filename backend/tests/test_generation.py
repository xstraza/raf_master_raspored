"""Pokretanja generisanja: zahtev, red, prekid i radnik. Podaci su iz primera u test_schedule_import."""

import datetime

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import worker
from app.config import settings
from app.generator import fake, local
from app.generator.contract import Mode, Solution, Status, Unplaced
from app.importing.convert import convert
from app.importing.loader import load
from app.importing.schedule_reader import parse_schedule
from app.models import (
    ChangeLog,
    ClassSession,
    GenerationRun,
    GenerationStatus,
    Placement,
    ScheduleOrigin,
    ScheduleStatus,
    ScheduleVersion,
    Semester,
)
from tests.test_schedule_import import RECORDS, ROWS, YEAR


@pytest.fixture
def semester(session: Session) -> Semester:
    """Semestar sa uvezenim rasporedom: šest časova i konačna verzija."""
    load(session, parse_schedule(convert(ROWS, RECORDS)[0]), YEAR)
    return session.scalars(select(ScheduleVersion)).one().semester


def request(client, semester: Semester, **body):
    return client.post(f"/api/semesters/{semester.id}/generation-runs", json=body)


def queued(client, semester: Semester, **body) -> int:
    response = request(client, semester, **body)
    assert response.status_code == 201, response.text
    return response.json()["id"]


def run_of(session: Session, run_id: int) -> GenerationRun:
    session.expire_all()
    return session.get(GenerationRun, run_id)


def versions(session: Session) -> list[ScheduleVersion]:
    return list(session.scalars(select(ScheduleVersion).order_by(ScheduleVersion.id)))


def class_ids(session: Session) -> list[int]:
    return list(session.scalars(select(ClassSession.id).order_by(ClassSession.id)))


def logs(session: Session, entity: str) -> list[ChangeLog]:
    return list(session.scalars(select(ChangeLog).where(ChangeLog.entity == entity).order_by(ChangeLog.id)))


# Zahtev


def test_request_is_queued_with_defaults_and_a_chosen_seed(client, session, semester):
    response = request(client, semester)

    assert response.status_code == 201
    body = response.json()
    assert (body["status"], body["semester_id"]) == ("queued", semester.id)
    assert (body["started_at"], body["finished_at"], body["result"], body["schedule_version"]) == (None,) * 4
    stored = dict(body["settings"])
    assert 0 <= stored.pop("seed") <= 2**31 - 1
    assert stored == {
        "time_limit_seconds": 60,
        "max_steps": None,
        "mode": "scratch",
        "base_version_id": None,
        "base_version_name": None,
    }
    (log,) = logs(session, "generation_run")
    assert (log.entity_id, log.action, log.academic_year) == (body["id"], "request", semester.academic_year)
    assert log.details == {"time_limit_seconds": 60, "seed": body["settings"]["seed"], "max_steps": None}


def test_request_keeps_the_given_settings(client, semester):
    body = request(client, semester, time_limit_seconds=600, seed=7, max_steps=1000).json()

    assert body["settings"] == {
        "time_limit_seconds": 600,
        "seed": 7,
        "max_steps": 1000,
        "mode": "scratch",
        "base_version_id": None,
        "base_version_name": None,
    }


@pytest.mark.parametrize(
    "body",
    [
        {"time_limit_seconds": 9},
        {"time_limit_seconds": 601},
        {"time_limit_seconds": 1.5},
        {"seed": -1},
        {"seed": 2**31},
        {"max_steps": 0},
        {"mode": "improve"},
        {"mode": "ponovo"},
    ],
)
def test_request_outside_the_limits_is_rejected(client, session, semester, body):
    assert request(client, semester, **body).status_code == 422
    assert session.scalars(select(GenerationRun)).all() == []


def test_request_for_unknown_semester_is_not_found(client):
    assert client.post("/api/semesters/999999/generation-runs", json={}).status_code == 404


def test_started_semester_still_gets_a_draft_that_cannot_become_final(client, session, semester):
    start = client.post(
        f"/api/semesters/{semester.id}/start", json={"start_date": "2026-10-05", "end_date": "2027-01-15"}
    )
    assert start.status_code == 200, start.text
    (final,) = versions(session)

    run_id = queued(client, semester, base_version_id=final.id)
    worker.process_next(session, fake.solve)

    run = run_of(session, run_id)
    assert run.status is GenerationStatus.DONE, run.error_message
    final, draft = versions(session)
    assert (final.status, draft.status) == (ScheduleStatus.FINAL, ScheduleStatus.DRAFT)
    refused = client.patch(f"/api/schedule-versions/{draft.id}", json={"status": "final"})
    assert refused.status_code == 409
    assert refused.json()["detail"] == "Semestar je pokrenut, pa se konačna verzija ne menja."


def test_request_for_a_semester_without_classes_is_refused(client, session, semester):
    empty = Semester(
        academic_year="2030/31",
        term=semester.term,
        days=semester.days,
        first_slot_start=semester.first_slot_start,
        slots_per_day=semester.slots_per_day,
        slot_minutes=semester.slot_minutes,
    )
    session.add(empty)
    session.flush()

    response = request(client, empty)

    assert response.status_code == 409
    assert response.json()["detail"] == "Semestar nema časove koje bi generator rasporedio."


def test_queue_holds_a_limited_number_of_waiting_runs(client, session, semester, monkeypatch):
    monkeypatch.setattr(settings, "generation_queue_limit", 2)
    first = queued(client, semester)
    queued(client, semester)

    full = request(client, semester)
    assert full.status_code == 409
    assert full.json()["detail"] == "Previše pokretanja već čeka. Sačekajte da se neko završi ili ga prekinite."

    # Prekinuto pokretanje više ne čeka, pa oslobađa mesto.
    assert client.post(f"/api/generation-runs/{first}/cancel").status_code == 200
    assert request(client, semester).status_code == 201


# Pregled


def test_runs_are_listed_newest_first_with_server_time(client, session, semester):
    first, second = queued(client, semester, seed=1), queued(client, semester, seed=2)

    response = client.get(f"/api/semesters/{semester.id}/generation-runs")

    assert response.status_code == 200
    body = response.json()
    assert [run["id"] for run in body["runs"]] == [second, first]
    assert datetime.datetime.fromisoformat(body["now"]).tzinfo is not None
    assert client.get(f"/api/generation-runs/{first}").json() == body["runs"][1]


def test_runs_of_unknown_semester_and_unknown_run_are_not_found(client):
    assert client.get("/api/semesters/999999/generation-runs").status_code == 404
    assert client.get("/api/generation-runs/999999").status_code == 404
    assert client.post("/api/generation-runs/999999/cancel").status_code == 404


# Prekid


def test_cancelled_waiting_run_is_never_started(client, session, semester):
    run_id = queued(client, semester)

    response = client.post(f"/api/generation-runs/{run_id}/cancel")

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "cancelled"
    assert body["finished_at"] is not None
    assert worker.process_next(session, fake.solve) is False
    assert len(versions(session)) == 1
    assert [(log.action, log.details) for log in logs(session, "generation_run")][1] == ("cancel", {"status": "queued"})


def test_finished_run_cannot_be_cancelled(client, session, semester):
    run_id = queued(client, semester)
    worker.process_next(session, fake.solve)

    response = client.post(f"/api/generation-runs/{run_id}/cancel")

    assert response.status_code == 409
    assert response.json()["detail"] == "Pokretanje je već završeno, pa ne može da se prekine."
    assert run_of(session, run_id).status is GenerationStatus.DONE


def test_run_cancelled_while_the_generator_works_leaves_no_version(client, session, semester):
    run_id = queued(client, semester)
    asked = []

    def solver(problem, solve_settings, should_stop):
        asked.append(should_stop())
        assert client.post(f"/api/generation-runs/{run_id}/cancel").status_code == 200
        asked.append(should_stop())
        return fake.solve(problem, solve_settings)

    assert worker.process_next(session, solver, poll_seconds=0) is True

    assert asked == [False, True]
    assert run_of(session, run_id).status is GenerationStatus.CANCELLED
    assert run_of(session, run_id).schedule_version_id is None
    assert len(versions(session)) == 1


# Radnik


def test_worker_has_nothing_to_do_without_waiting_runs(session, semester):
    assert worker.process_next(session, fake.solve) is False


def test_complete_outcome_is_written_as_a_new_draft(client, session, semester):
    (final,) = versions(session)
    before = {(p.class_session_id, p.day, p.start_slot, p.room_id) for p in final.placements}
    run_id = queued(client, semester)

    assert worker.process_next(session, fake.solve) is True

    run = run_of(session, run_id)
    assert run.status is GenerationStatus.DONE
    assert (run.error_message, run.started_at is not None, run.finished_at is not None) == (None, True, True)
    final, version = versions(session)
    assert run.schedule_version_id == version.id
    assert (version.status, version.origin, version.semester_id) == (
        ScheduleStatus.DRAFT,
        ScheduleOrigin.GENERATED,
        semester.id,
    )
    assert version.name.startswith("Generisana ")
    assert sorted(p.class_session_id for p in version.placements) == class_ids(session)
    assert not any(p.locked for p in version.placements)
    # Postojeća verzija je ostala kakva je bila.
    assert final.status is ScheduleStatus.FINAL
    assert {(p.class_session_id, p.day, p.start_slot, p.room_id) for p in final.placements} == before

    result = run.result
    assert (result["outcome"], result["placed"], result["unplaced"], result["hard_violations"]) == ("complete", 6, [], 0)
    assert result["score"] == sum(rule["penalty"] for rule in result["rules"].values())
    # Pravilo koje raspored ne krši stoji u ishodu sa nulom.
    assert result["rules"]["teacher_gap"] == {"units": 0, "penalty": 0}
    assert set(result["rules"]) == {
        "teacher_gap",
        "group_gap",
        "teaching_day",
        "daily_limit",
        "exercise_before_lecture",
        "early_slot",
        "late_slot",
    }
    evaluation = client.get(f"/api/schedule-versions/{version.id}/evaluation").json()
    assert (evaluation["score"], evaluation["hard_violations"]) == (result["score"], 0)

    (log,) = logs(session, "schedule_version")
    assert (log.entity_id, log.action, log.subject) == (version.id, "generate", version.name)
    assert log.details == {"generation_run_id": run_id, "placed": 6, "unplaced": 0}

    body = client.get(f"/api/generation-runs/{run_id}").json()
    assert body["schedule_version"] == {"id": version.id, "name": version.name, "status": "draft"}


def test_generator_gets_the_stored_settings(client, session, semester):
    queued(client, semester, time_limit_seconds=30, seed=11, max_steps=500)
    seen = []

    def solver(problem, solve_settings, should_stop):
        seen.append((solve_settings, len(problem.classes), dict(problem.locked), dict(problem.initial)))
        return fake.solve(problem, solve_settings)

    worker.process_next(session, solver)

    ((solve_settings, classes, locked, initial),) = seen
    assert (solve_settings.time_limit_seconds, solve_settings.seed, solve_settings.max_steps) == (30.0, 11, 500)
    assert solve_settings.mode is Mode.SCRATCH
    # Pokretanje je „ispočetka” i bez polazne verzije: raspoređuju se svi časovi.
    assert (classes, locked, initial) == (6, {}, {})


def test_runs_are_taken_oldest_first_one_at_a_time(client, session, semester):
    first, second = queued(client, semester, seed=1), queued(client, semester, seed=2)

    worker.process_next(session, fake.solve)

    assert run_of(session, first).status is GenerationStatus.DONE
    assert run_of(session, second).status is GenerationStatus.QUEUED

    worker.process_next(session, fake.solve)

    assert run_of(session, second).status is GenerationStatus.DONE
    assert len(versions(session)) == 3


def test_partial_outcome_keeps_the_version_and_the_reasons(client, session, semester):
    run_id = queued(client, semester)
    left_out = class_ids(session)[-1]

    def solver(problem, solve_settings, should_stop):
        solution = fake.solve(problem, solve_settings)
        placements = {class_id: spot for class_id, spot in solution.placements.items() if class_id != left_out}
        return Solution(placements, [Unplaced(left_out, "Nastavnik je zauzet u svim terminima.")], Status.PARTIAL)

    worker.process_next(session, solver)

    run = run_of(session, run_id)
    assert run.status is GenerationStatus.DONE
    version = versions(session)[-1]
    assert sorted(p.class_session_id for p in version.placements) == class_ids(session)[:-1]
    assert (run.result["outcome"], run.result["placed"]) == ("partial", 5)
    (unplaced,) = run.result["unplaced"]
    assert unplaced["class_session_id"] == left_out
    assert unplaced["reason"] == "Nastavnik je zauzet u svim terminima."
    assert unplaced["name"] == "Crtanje, vežbe, Osoba"
    assert logs(session, "schedule_version")[0].details["unplaced"] == 1


def test_unsolvable_outcome_fails_with_the_class_and_the_reason(client, session, semester):
    run_id = queued(client, semester)
    stuck = class_ids(session)[-1]

    def solver(problem, solve_settings, should_stop):
        return Solution({}, [Unplaced(stuck, "Nijedna učionica nije traženog tipa")], Status.UNSOLVABLE)

    worker.process_next(session, solver)

    run = run_of(session, run_id)
    assert run.status is GenerationStatus.FAILED
    assert run.error_message == (
        "Raspored ne može da se napravi. "
        "Crtanje, vežbe, Osoba: Nijedna učionica nije traženog tipa."
    )
    assert (run.result, run.schedule_version_id, run.finished_at is not None) == (None, None, True)
    assert len(versions(session)) == 1


def test_unsolvable_message_names_only_the_first_few_classes():
    unplaced = [{"name": f"Čas {number}", "reason": "Nema mesta."} for number in range(1, 8)]

    message = worker.unsolvable_message(unplaced)

    assert message == (
        "Raspored ne može da se napravi. Čas 1: Nema mesta. Čas 2: Nema mesta. Čas 3: Nema mesta. "
        "Čas 4: Nema mesta. Čas 5: Nema mesta. i još 2."
    )


def test_generator_error_fails_the_run_without_details(client, session, semester):
    run_id = queued(client, semester)

    def solver(problem, solve_settings, should_stop):
        raise RuntimeError("tajni detalj iz generatora")

    assert worker.process_next(session, solver) is True

    run = run_of(session, run_id)
    assert (run.status, run.error_message) == (GenerationStatus.FAILED, worker.GENERAL_ERROR)
    assert "tajni" not in client.get(f"/api/generation-runs/{run_id}").text
    assert len(versions(session)) == 1


def test_outcome_with_a_hard_violation_is_not_written(client, session, semester):
    run_id = queued(client, semester)

    def solver(problem, solve_settings, should_stop):
        solution = fake.solve(problem, solve_settings)
        first, second, *_ = sorted(solution.placements)
        # Dva časa na istom mestu: učionica je zauzeta dva puta.
        return Solution({**solution.placements, second: solution.placements[first]}, [], Status.COMPLETE)

    worker.process_next(session, solver)

    run = run_of(session, run_id)
    assert (run.status, run.error_message) == (GenerationStatus.FAILED, worker.HARD_VIOLATION)
    assert len(versions(session)) == 1
    assert session.scalars(select(Placement).where(Placement.schedule_version_id != versions(session)[0].id)).all() == []


def test_outcome_is_not_written_when_a_class_disappears_meanwhile(client, session, semester):
    run_id = queued(client, semester)

    def solver(problem, solve_settings, should_stop):
        solution = fake.solve(problem, solve_settings)
        session.delete(session.get(ClassSession, class_ids(session)[-1]))
        session.commit()
        return solution

    worker.process_next(session, solver)

    run = run_of(session, run_id)
    assert (run.status, run.error_message) == (GenerationStatus.FAILED, worker.DATA_CHANGED)
    assert len(versions(session)) == 1


def test_outcome_is_dropped_when_the_run_disappears_meanwhile(client, session, semester):
    run_id = queued(client, semester)

    def solver(problem, solve_settings, should_stop):
        session.delete(session.get(GenerationRun, run_id))
        session.commit()
        assert should_stop() is True
        return fake.solve(problem, solve_settings)

    assert worker.process_next(session, solver, poll_seconds=0) is True

    assert run_of(session, run_id) is None
    assert len(versions(session)) == 1


def test_worker_asked_to_stop_fails_the_run(client, session, semester):
    run_id = queued(client, semester)
    asked = []

    def solver(problem, solve_settings, should_stop):
        asked.append(should_stop())
        return fake.solve(problem, solve_settings)

    worker.process_next(session, solver, stopping=lambda: True)

    run = run_of(session, run_id)
    assert asked == [True]
    assert (run.status, run.error_message) == (GenerationStatus.FAILED, worker.INTERRUPTED)
    assert len(versions(session)) == 1


def test_run_state_is_read_at_most_once_per_poll(client, session, semester):
    run_id = queued(client, semester)
    run = run_of(session, run_id)
    run.status = GenerationStatus.CANCELLED
    session.commit()
    now = [100.0]

    should_stop = worker.stop_watch(session, run_id, lambda: False, poll_seconds=1.0, clock=lambda: now[0])

    # Pre isteka sekunde stanje se ne čita, pa se prekid još ne vidi.
    now[0] = 100.9
    assert should_stop() is False
    now[0] = 101.0
    assert should_stop() is True
    # Jednom viđen prekid ostaje.
    now[0] = 101.1
    assert should_stop() is True


def test_startup_marks_abandoned_runs_as_failed(client, session, semester):
    abandoned, waiting = queued(client, semester), queued(client, semester)
    run = run_of(session, abandoned)
    run.status = GenerationStatus.RUNNING
    session.commit()

    assert worker.sweep(session) == 1

    run = run_of(session, abandoned)
    assert (run.status, run.error_message, run.finished_at is not None) == (
        GenerationStatus.FAILED,
        worker.INTERRUPTED,
        True,
    )
    assert run_of(session, waiting).status is GenerationStatus.QUEUED
    assert worker.sweep(session) == 0


def test_version_is_named_by_local_date_and_time():
    winter = datetime.datetime(2026, 12, 30, 13, 5, tzinfo=datetime.UTC)
    summer = datetime.datetime(2027, 6, 1, 22, 30, tzinfo=datetime.UTC)

    assert worker.version_name(winter) == "Generisana 30.12.2026. 14:05"
    assert worker.version_name(summer) == "Generisana 2.6.2027. 00:30"


def test_own_generator_runs_behind_the_worker(client, session, semester):
    run_id = queued(client, semester, seed=3, max_steps=200)

    worker.process_next(session, local.solve)

    run = run_of(session, run_id)
    assert run.status is GenerationStatus.DONE, run.error_message
    assert (run.result["outcome"], run.result["hard_violations"], run.result["placed"]) == ("complete", 0, 6)


# Polazna verzija i režim


def spots(version: ScheduleVersion) -> dict[int, tuple[int, int, int, bool]]:
    return {p.class_session_id: (p.day, p.start_slot, p.room_id, p.locked) for p in version.placements}


def lock(session: Session, version: ScheduleVersion, count: int) -> list[Placement]:
    """Zaključava prvih nekoliko smeštaja verzije, po času."""
    chosen = sorted(version.placements, key=lambda placement: placement.class_session_id)[:count]
    for placement in chosen:
        placement.locked = True
    session.commit()
    return chosen


def test_request_keeps_the_base_version_and_the_mode(client, session, semester):
    (final,) = versions(session)

    body = request(client, semester, base_version_id=final.id, mode="improve").json()

    stored = body["settings"]
    assert (stored["mode"], stored["base_version_id"], stored["base_version_name"]) == (
        "improve",
        final.id,
        "Trenutni raspored",
    )
    (log,) = logs(session, "generation_run")
    assert (log.details["mode"], log.details["base_version"]) == ("improve", "Trenutni raspored")


def test_base_version_must_exist_in_the_semester(client, session, semester):
    other = Semester(
        academic_year="2030/31",
        term=semester.term,
        days=semester.days,
        first_slot_start=semester.first_slot_start,
        slots_per_day=semester.slots_per_day,
        slot_minutes=semester.slot_minutes,
    )
    foreign = ScheduleVersion(semester=other, name="Tuđa", origin=ScheduleOrigin.MANUAL)
    session.add_all([other, foreign])
    session.flush()

    for version_id in (foreign.id, 999999):
        response = request(client, semester, base_version_id=version_id)
        assert response.status_code == 404
        assert response.json()["detail"] == "Verzija rasporeda ne postoji."
    assert session.scalars(select(GenerationRun)).all() == []


def test_from_scratch_keeps_only_the_locked_placements_of_the_base(client, session, semester):
    (final,) = versions(session)
    locked = {p.class_session_id: (p.day, p.start_slot, p.room_id) for p in lock(session, final, 2)}
    before = spots(final)
    run_id = queued(client, semester, base_version_id=final.id)
    seen = []

    def solver(problem, solve_settings, should_stop):
        seen.append((solve_settings.mode, dict(problem.locked), dict(problem.initial)))
        return fake.solve(problem, solve_settings)

    worker.process_next(session, solver)

    ((mode, given_locked, given_initial),) = seen
    assert (mode, given_initial) == (Mode.SCRATCH, {})
    assert {class_id: tuple(spot) for class_id, spot in given_locked.items()} == locked
    run = run_of(session, run_id)
    assert run.status is GenerationStatus.DONE, run.error_message
    final, version = versions(session)
    made = spots(version)
    # Zaključani su na istom mestu i ostaju zaključani. Ostali nisu zaključani.
    assert {class_id: spot[:3] for class_id, spot in made.items() if spot[3]} == locked
    assert sorted(made) == class_ids(session)
    # Polazna verzija se ne menja.
    assert spots(final) == before
    assert (run.result["locked"], run.result["placed"]) == (2, 6)
    assert run.result["base"] == {
        "placed": 6,
        "score": client.get(f"/api/schedule-versions/{final.id}/evaluation").json()["score"],
        "hard_violations": 0,
    }


def test_run_without_a_base_version_has_nothing_locked_and_nothing_to_compare(client, session, semester):
    lock(session, versions(session)[0], 2)
    run_id = queued(client, semester)

    worker.process_next(session, fake.solve)

    run = run_of(session, run_id)
    assert (run.result["locked"], run.result["base"]) == (0, None)
    assert not any(p.locked for p in versions(session)[-1].placements)


def test_improve_starts_from_the_base_and_is_not_worse(client, session, semester):
    (final,) = versions(session)
    locked = {p.class_session_id for p in lock(session, final, 1)}
    before = spots(final)
    run_id = queued(client, semester, base_version_id=final.id, mode="improve", seed=5, max_steps=3000)
    seen = []

    def solver(problem, solve_settings, should_stop):
        seen.append((solve_settings.mode, set(problem.locked), set(problem.initial)))
        return local.solve(problem, solve_settings, should_stop)

    worker.process_next(session, solver)

    ((mode, given_locked, given_initial),) = seen
    assert (mode, given_locked) == (Mode.IMPROVE, locked)
    assert given_initial == set(class_ids(session)) - locked
    run = run_of(session, run_id)
    assert run.status is GenerationStatus.DONE, run.error_message
    final, version = versions(session)
    assert spots(final) == before
    made = spots(version)
    assert {class_id: made[class_id] for class_id in locked} == {class_id: before[class_id] for class_id in locked}
    assert (run.result["outcome"], run.result["hard_violations"]) == ("complete", 0)
    assert run.result["score"] <= run.result["base"]["score"]


def test_run_fails_when_the_base_version_is_deleted_before_it_starts(client, session, semester):
    (final,) = versions(session)
    copy = client.post(f"/api/schedule-versions/{final.id}/copy", json={}).json()
    run_id = queued(client, semester, base_version_id=copy["id"])
    assert client.delete(f"/api/schedule-versions/{copy['id']}").status_code == 204

    assert worker.process_next(session, fake.solve) is True

    run = run_of(session, run_id)
    assert run.status is GenerationStatus.FAILED
    assert run.error_message == "Polazna verzija više ne postoji. Pokrenite ponovo sa drugom verzijom."
    assert len(versions(session)) == 1


@pytest.mark.parametrize("solver", [fake.solve, local.solve])
def test_locked_placements_in_conflict_fail_with_both_classes_named(client, session, semester, solver):
    (final,) = versions(session)
    first, second = lock(session, final, 2)
    # Časovi dele grupu, pa u istom terminu ne mogu oba, svaki u svojoj učionici.
    second.day, second.start_slot = first.day, first.start_slot
    session.commit()
    names = worker.class_names(session, [first.class_session_id, second.class_session_id])
    run_id = queued(client, semester, base_version_id=final.id, max_steps=100)

    worker.process_next(session, solver)

    run = run_of(session, run_id)
    assert run.status is GenerationStatus.FAILED
    assert run.error_message == (
        "Raspored ne može da se napravi. "
        f"{names[second.class_session_id]}: Zaključani smeštaj se preklapa sa drugim zaključanim smeštajem: "
        f"{names[first.class_session_id]}."
    )
    assert len(versions(session)) == 1


# Provera izvodljivosti


def unavailable(client, semester: Semester, last_name: str, cells: list[list[int]]) -> None:
    teacher = next(t for t in client.get("/api/teachers").json() if t["last_name"] == last_name)
    response = client.put(
        f"/api/semesters/{semester.id}/teachers/{teacher['id']}/availability", json={"unavailable": cells}
    )
    assert response.status_code == 200, response.text


def test_request_is_refused_while_a_teacher_has_no_room_for_the_classes(client, session, semester):
    everything = [[day, slot] for day in semester.days for slot in range(semester.slots_per_day)]
    unavailable(client, semester, "Petrović", everything)

    response = request(client, semester)

    assert response.status_code == 409
    assert response.json()["detail"] == (
        "Dostupnost ne ostavlja mesta za časove ovih nastavnika: Petar Petrović. "
        "Ispravite dostupnost na stranici „Dostupnost”, pa pokrenite ponovo."
    )
    assert session.scalars(select(GenerationRun)).all() == []

    unavailable(client, semester, "Petrović", [])
    assert request(client, semester).status_code == 201


def test_feasibility_warning_does_not_stop_the_request(client, session, semester):
    # Petrović drži tri slota. Ostaju mu četiri slobodna u nizu: tesno, ali moguće.
    most = [[day, slot] for day in semester.days for slot in range(semester.slots_per_day)][4:]
    unavailable(client, semester, "Petrović", most)
    overview = client.get(f"/api/semesters/{semester.id}/availability").json()
    levels = [f["level"] for row in overview["teachers"] for f in row["findings"]]
    assert levels == ["warning"]

    assert request(client, semester).status_code == 201


def test_infeasible_message_names_only_the_first_few_teachers():
    from app.api.generation import infeasible_message

    message = infeasible_message([f"Nastavnik {number}" for number in range(1, 8)])

    assert "Nastavnik 5 i još 2." in message
    assert "Nastavnik 6" not in message
