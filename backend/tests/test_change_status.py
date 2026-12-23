"""Stanje izmena termina i oznaka „bez nadoknade”."""

import datetime

import pytest
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.api import occurrence_changes
from app.models import ChangeLog, OccurrenceChange
from tests.test_events import rooms  # noqa: F401
from tests.test_makeups import COMPILERS, DRAWING, FRIDAY, LECTURE, NEXT_MONDAY, cancel, make_up
from tests.test_schedule_weeks import started, week, winter  # noqa: F401


@pytest.fixture
def on(monkeypatch):
    """Postavlja današnji datum."""

    def set_today(day: str) -> None:
        monkeypatch.setattr(occurrence_changes, "today", lambda: datetime.date.fromisoformat(day))

    return set_today


def listed(client, semester) -> dict[int, str]:
    changes = client.get(f"/api/semesters/{semester.id}/occurrence-changes").json()
    return {change["id"]: change["status"] for change in changes}


def flag(client, change: dict, no_makeup: bool = True):
    return client.patch(f"/api/occurrence-changes/{change['id']}", json={"no_makeup": no_makeup})


def test_all_four_statuses_are_listed(client, started, rooms, on):
    waiting = cancel(client, started, LECTURE).json()
    scheduled = cancel(client, started, COMPILERS).json()
    make_up(client, scheduled, NEXT_MONDAY, 5, rooms["Raf 12"])
    made_up = cancel(client, started, DRAWING).json()
    make_up(client, made_up, FRIDAY, 0, rooms["Raf 12"])
    dropped = cancel(client, started, ("2026-10-19", 0)).json()
    flag(client, dropped)
    on("2026-10-18")

    assert listed(client, started) == {
        waiting["id"]: "pending",
        scheduled["id"]: "scheduled",
        made_up["id"]: "made_up",
        dropped["id"]: "no_makeup",
    }


@pytest.mark.parametrize(
    ("today", "status"),
    [("2026-10-18", "scheduled"), (NEXT_MONDAY, "scheduled"), ("2026-10-20", "made_up")],
)
def test_makeup_counts_as_made_up_from_the_day_after(client, started, rooms, on, today, status):
    change = cancel(client, started, COMPILERS).json()
    make_up(client, change, NEXT_MONDAY, 5, rooms["Raf 12"])
    on(today)

    assert listed(client, started) == {change["id"]: status}


def test_listed_change_carries_everything_the_page_shows(client, started, rooms, on):
    session_id = cancel(client, started, COMPILERS).json()["original"]["class_session_id"]
    client.delete(f"/api/occurrence-changes/{next(iter(listed(client, started)))}")
    body = {"class_session_id": session_id, "date": FRIDAY, "reason": "Konferencija"}
    change = client.post(f"/api/semesters/{started.id}/occurrence-changes", json=body).json()
    make_up(client, change, NEXT_MONDAY, 5, rooms["Raf 12"])
    on("2026-10-18")

    [row] = client.get(f"/api/semesters/{started.id}/occurrence-changes").json()

    original, makeup = row["original"], row["makeup"]
    assert (row["reason"], row["status"], row["no_makeup"]) == ("Konferencija", "scheduled", False)
    assert (original["course"]["name"], original["class_type"]) == ("Kompajleri (Prevodioci)", "lecture")
    assert original["teacher"]["last_name"] == "Jovanović"
    assert [group["name"] for group in original["student_groups"]] == ["311"]
    assert (original["date"], original["start_slot"], original["room"]["name"]) == (FRIDAY, 10, "Kolarac 1")
    assert (makeup["date"], makeup["start_slot"], makeup["room"]["name"]) == (NEXT_MONDAY, 5, "Raf 12")


def test_no_makeup_is_set_and_logged(client, session, started):
    change = cancel(client, started, COMPILERS).json()

    response = flag(client, change)

    assert response.status_code == 200
    assert (response.json()["no_makeup"], response.json()["status"]) == (True, "no_makeup")
    log = session.scalars(select(ChangeLog).where(ChangeLog.action == "no_makeup")).one()
    assert (log.entity_id, log.details) == (change["id"], {"no_makeup": True})


def test_flagged_occurrence_leaves_the_waiting_list_and_returns_when_unflagged(client, started):
    change = cancel(client, started, COMPILERS).json()

    flag(client, change)
    assert week(client, started, FRIDAY)["pending"] == []

    response = flag(client, change, False)
    assert (response.json()["no_makeup"], response.json()["status"]) == (False, "pending")
    assert [c["id"] for c in week(client, started, FRIDAY)["pending"]] == [change["id"]]


def test_flagged_occurrence_stays_cancelled(client, started):
    change = cancel(client, started, COMPILERS).json()
    flag(client, change)

    slots = [(p["date"], p["start_slot"]) for p in week(client, started, FRIDAY)["placements"]]

    assert COMPILERS not in slots


def test_occurrence_with_a_makeup_cannot_be_flagged(client, started, rooms):
    change = cancel(client, started, COMPILERS).json()
    make_up(client, change, NEXT_MONDAY, 5, rooms["Raf 12"])

    response = flag(client, change)

    assert response.status_code == 409
    assert response.json()["detail"] == (
        "Termin ima nadoknadu, pa ne može da bude „bez nadoknade”. Prvo uklonite nadoknadu."
    )
    client.delete(f"/api/occurrence-changes/{change['id']}/makeup")
    assert flag(client, change).status_code == 200


def test_flagged_occurrence_cannot_get_a_makeup(client, started, rooms):
    change = cancel(client, started, COMPILERS).json()
    flag(client, change)

    response = make_up(client, change, NEXT_MONDAY, 5, rooms["Raf 12"])

    assert response.status_code == 409
    assert response.json()["detail"] == "Termin je označen kao „bez nadoknade”. Prvo skinite oznaku."


def test_setting_the_same_flag_twice_is_logged_once(client, session, started):
    change = cancel(client, started, COMPILERS).json()

    flag(client, change)
    flag(client, change)

    assert len(session.scalars(select(ChangeLog).where(ChangeLog.action == "no_makeup")).all()) == 1


def test_flagged_occurrence_can_be_restored(client, started):
    change = cancel(client, started, COMPILERS).json()
    flag(client, change)

    assert client.delete(f"/api/occurrence-changes/{change['id']}").status_code == 204
    assert listed(client, started) == {}


def test_database_refuses_a_flag_beside_a_makeup(client, session, started, rooms):
    change = cancel(client, started, COMPILERS).json()
    make_up(client, change, NEXT_MONDAY, 5, rooms["Raf 12"])

    session.get(OccurrenceChange, change["id"]).no_makeup = True

    with pytest.raises(IntegrityError):
        session.flush()


def test_unknown_change_cannot_be_flagged(client, started):
    assert flag(client, {"id": 0}).status_code == 404
