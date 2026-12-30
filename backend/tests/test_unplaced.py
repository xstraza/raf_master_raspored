"""Neraspoređeni časovi verzije: spisak sa razlogom, ručno smeštanje i zabrana konačne verzije."""

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import worker
from app.generator import fake
from app.generator.contract import Solution, Status, Unplaced
from app.importing.convert import convert
from app.importing.loader import load
from app.importing.schedule_reader import parse_schedule
from app.models import ChangeLog, ClassSession, Placement, Room, ScheduleVersion, Semester
from tests.test_schedule_import import RECORDS, ROWS, YEAR

REASON = "Nastavnik je zauzet u svim terminima."


@pytest.fixture
def semester(session: Session) -> Semester:
    """Semestar sa uvezenim rasporedom: šest časova i konačna verzija."""
    load(session, parse_schedule(convert(ROWS, RECORDS)[0]), YEAR)
    return session.scalars(select(ScheduleVersion)).one().semester


def left_out(session: Session) -> int:
    """Čas koji generator u testu ne smešta: Crtanje, vežbe, Osoba."""
    return session.scalars(select(ClassSession.id).order_by(ClassSession.id)).all()[-1]


@pytest.fixture
def partial(client, session, semester) -> ScheduleVersion:
    """Nacrt koji je generator napravio bez jednog časa."""
    missing = left_out(session)

    def solver(problem, solve_settings, should_stop):
        solution = fake.solve(problem, solve_settings)
        placements = {class_id: spot for class_id, spot in solution.placements.items() if class_id != missing}
        return Solution(placements, [Unplaced(missing, REASON)], Status.PARTIAL)

    assert client.post(f"/api/semesters/{semester.id}/generation-runs", json={}).status_code == 201
    worker.process_next(session, solver)
    return session.scalars(select(ScheduleVersion).order_by(ScheduleVersion.id.desc())).first()


def schedule(client, version: ScheduleVersion) -> dict:
    return client.get(f"/api/semesters/{version.semester_id}/schedule", params={"version_id": version.id}).json()


def free_spot(session: Session, version: ScheduleVersion, class_session_id: int) -> dict:
    """Prvo mesto koje server prima za čas: probom, redom po danu, slotu i učionici."""
    rooms = session.scalars(select(Room.id).order_by(Room.id)).all()
    return {"class_session_id": class_session_id, "day": 4, "start_slot": 0, "room_id": rooms[-1]}


def place(client, version: ScheduleVersion, **body):
    return client.post(f"/api/schedule-versions/{version.id}/placements", json=body)


def test_complete_version_has_no_unplaced_classes(client, session, semester):
    (final,) = session.scalars(select(ScheduleVersion)).all()

    assert schedule(client, final)["unplaced"] == []


def test_partial_version_lists_the_unplaced_class_with_the_reason(client, session, partial):
    (unplaced,) = schedule(client, partial)["unplaced"]

    assert unplaced["class_session_id"] == left_out(session)
    assert (unplaced["course"]["name"], unplaced["class_type"], unplaced["teacher"]["last_name"]) == (
        "Crtanje",
        "exercise",
        "Osoba",
    )
    assert unplaced["reason"] == REASON
    assert unplaced["duration_slots"] >= 1
    assert [group["name"] for group in unplaced["student_groups"]] == sorted(
        group["name"] for group in unplaced["student_groups"]
    )


def test_copy_of_a_partial_version_lists_the_class_without_a_reason(client, session, partial):
    copy = client.post(f"/api/schedule-versions/{partial.id}/copy", json={}).json()

    (unplaced,) = client.get(
        f"/api/semesters/{partial.semester_id}/schedule", params={"version_id": copy["id"]}
    ).json()["unplaced"]

    assert (unplaced["class_session_id"], unplaced["reason"]) == (left_out(session), None)


def test_unplaced_class_is_placed_by_hand_and_leaves_the_list(client, session, partial):
    missing = left_out(session)
    spot = free_spot(session, partial, missing)

    response = place(client, partial, **spot)

    assert response.status_code == 201, response.text
    body = response.json()
    assert (body["class_session_id"], body["day"], body["start_slot"], body["room"]["id"], body["locked"]) == (
        missing,
        4,
        0,
        spot["room_id"],
        False,
    )
    shown = schedule(client, partial)
    assert shown["unplaced"] == []
    assert body["id"] in [placement["id"] for placement in shown["placements"]]
    log = session.scalars(select(ChangeLog).where(ChangeLog.action == "place")).one()
    assert (log.entity, log.entity_id, log.subject) == ("placement", body["id"], "Crtanje, vežbe, Osoba")
    assert log.details == {"to": {"day": 4, "start_slot": 0, "room_id": spot["room_id"]}}


def test_class_that_is_already_placed_is_not_placed_twice(client, session, partial):
    spot = free_spot(session, partial, left_out(session))
    assert place(client, partial, **spot).status_code == 201

    again = place(client, partial, **{**spot, "day": 3})

    assert again.status_code == 409
    assert again.json()["detail"] == "Čas je već raspoređen u ovoj verziji."


def test_unplaced_class_is_not_placed_over_another_class(client, session, partial):
    taken = session.scalars(select(Placement).where(Placement.schedule_version_id == partial.id)).first()

    response = place(
        client,
        partial,
        class_session_id=left_out(session),
        day=taken.day,
        start_slot=taken.start_slot,
        room_id=taken.room_id,
    )

    assert response.status_code == 409
    assert response.json()["detail"].startswith("Termin je zauzet. Preklapa se sa časom „")
    assert len(schedule(client, partial)["unplaced"]) == 1


@pytest.mark.parametrize(
    ("change", "detail"),
    [
        ({"class_session_id": 999999}, "Čas ne postoji u ovom semestru."),
        ({"day": 6}, "Dan nije radni dan semestra."),
        ({"start_slot": 11}, "Čas ne staje u dan od izabranog slota."),
        ({"room_id": 999999}, "Učionica ne postoji."),
    ],
)
def test_placing_outside_the_semester_grid_or_data_is_rejected(client, session, partial, change, detail):
    response = place(client, partial, **{**free_spot(session, partial, left_out(session)), **change})

    assert response.status_code == 422
    assert response.json()["detail"] == detail


def test_placing_in_an_unknown_version_is_not_found(client, session, partial):
    assert place(client, partial, class_session_id=1, day=0, start_slot=0).status_code == 422
    response = client.post("/api/schedule-versions/999999/placements", json=free_spot(session, partial, 1))
    assert response.status_code == 404


def test_version_with_an_unplaced_class_cannot_become_final(client, session, partial):
    refused = client.patch(f"/api/schedule-versions/{partial.id}", json={"status": "final"})

    assert refused.status_code == 409
    assert refused.json()["detail"] == "Verzija ima neraspoređene časove (1), pa ne može da bude konačna."

    assert place(client, partial, **free_spot(session, partial, left_out(session))).status_code == 201
    accepted = client.patch(f"/api/schedule-versions/{partial.id}", json={"status": "final"})
    assert accepted.status_code == 200, accepted.text
    assert accepted.json()["status"] == "final"


def test_dated_week_has_no_unplaced_list(client, session, semester):
    start = client.post(
        f"/api/semesters/{semester.id}/start", json={"start_date": "2026-10-05", "end_date": "2027-01-15"}
    )
    assert start.status_code == 200

    week = client.get(f"/api/semesters/{semester.id}/schedule", params={"week": "2026-10-05"}).json()

    assert week["unplaced"] == []
