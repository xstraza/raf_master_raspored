"""Otkazivanje jednog termina časa. Raspored je iz primera u test_schedule_import."""

import pytest
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.models import ChangeLog, OccurrenceChange, Semester
from tests.test_events import book, guest, rooms  # noqa: F401
from tests.test_non_teaching import ARMISTICE, add
from tests.test_schedule_weeks import slots, started, week, winter  # noqa: F401

# Časovi iz primera, u nedelji od 12. 10. 2026:
# ponedeljak 12. 10: Uvod predavanja, Raf 6, slotovi 0–2
# utorak 13. 10: Uvod vežbe, Raf 3, slotovi 0–1 i 2–3
# sreda 14. 10: Uvod demonstracije, Raf 3, slot 8
# četvrtak 15. 10: Crtanje, Raf 12, slotovi 4–6
# petak 16. 10: Kompajleri, Kolarac 1, slotovi 10–11
MONDAY, FRIDAY = "2026-10-12", "2026-10-16"


def occurrence(client, semester: Semester, day: str) -> dict:
    """Prvi termin koji se održava tog datuma."""
    return next(p for p in week(client, semester, day)["placements"] if p["date"] == day)


def cancel(client, semester: Semester, day: str, reason: str | None = None, class_session_id: int | None = None):
    if class_session_id is None:
        class_session_id = occurrence(client, semester, day)["class_session_id"]
    body = {"class_session_id": class_session_id, "date": day}
    if reason is not None:
        body["reason"] = reason
    return client.post(f"/api/semesters/{semester.id}/occurrence-changes", json=body)


def test_occurrence_is_cancelled_and_logged(client, session, started):
    lecture = occurrence(client, started, MONDAY)

    response = cancel(client, started, MONDAY, "Bolovanje")

    assert response.status_code == 201
    change = response.json()
    assert change == {
        "id": change["id"],
        "reason": "Bolovanje",
        "original": lecture,
        "makeup": None,
        "no_makeup": False,
        "status": "pending",
    }
    log = session.scalars(select(ChangeLog).where(ChangeLog.entity == "occurrence_change")).one()
    assert (log.entity_id, log.action) == (change["id"], "cancel")
    assert log.details == {
        "class_session_id": lecture["class_session_id"],
        "original_date": MONDAY,
        "reason": "Bolovanje",
        "makeup": None,
    }


def test_cancelled_occurrence_is_not_in_its_week_and_other_weeks_are_unchanged(client, started):
    cancel(client, started, MONDAY)

    assert slots(week(client, started, MONDAY)) == [
        ("2026-10-13", 1, 0),
        ("2026-10-13", 1, 2),
        ("2026-10-14", 2, 8),
        ("2026-10-15", 3, 4),
        ("2026-10-16", 4, 10),
    ]
    assert len(week(client, started, "2026-10-19")["placements"]) == 6
    assert len(week(client, started, "2026-11-02")["placements"]) == 6
    assert len(client.get(f"/api/semesters/{started.id}/schedule").json()["placements"]) == 6


def test_reason_is_optional_and_blank_is_stored_as_none(client, started):
    assert cancel(client, started, MONDAY).json()["reason"] is None
    assert cancel(client, started, FRIDAY, "   ").json()["reason"] is None


def test_cancelled_occurrences_wait_in_every_week_until_they_are_made_up(client, started):
    first = cancel(client, started, FRIDAY, "Konferencija").json()
    second = cancel(client, started, MONDAY).json()

    for day in [MONDAY, "2026-11-23", "2027-01-11"]:
        assert week(client, started, day)["pending"] == [second, first]
    assert client.get(f"/api/semesters/{started.id}/schedule").json()["pending"] == []
    assert client.get(f"/api/semesters/{started.id}/occurrence-changes").json() == [second, first]


def test_same_class_can_be_cancelled_in_different_weeks(client, started):
    assert cancel(client, started, MONDAY).status_code == 201
    assert cancel(client, started, "2026-10-19").status_code == 201

    assert [c["original"]["date"] for c in week(client, started, MONDAY)["pending"]] == [MONDAY, "2026-10-19"]


def test_occurrence_cannot_be_cancelled_twice(client, started):
    lecture = occurrence(client, started, MONDAY)
    cancel(client, started, MONDAY)

    response = cancel(client, started, MONDAY, class_session_id=lecture["class_session_id"])

    assert response.status_code == 409
    assert response.json()["detail"] == "Termin ovog časa je u toj nedelji već otkazan."


@pytest.mark.parametrize("day", ["2026-10-13", "2026-10-17", "2026-10-05", "2027-01-18"])
def test_class_cannot_be_cancelled_on_a_date_it_does_not_run(client, started, day):
    lecture = occurrence(client, started, MONDAY)

    response = cancel(client, started, day, class_session_id=lecture["class_session_id"])

    assert response.status_code == 422
    assert response.json()["detail"] == "Čas se tog datuma ne održava."
    assert week(client, started, MONDAY)["pending"] == []


def test_class_cannot_be_cancelled_on_a_non_teaching_day(client, started):
    lecture = occurrence(client, started, MONDAY)
    add(client, started, {**ARMISTICE, "from_date": MONDAY, "to_date": MONDAY})

    response = cancel(client, started, MONDAY, class_session_id=lecture["class_session_id"])

    assert response.status_code == 422
    assert response.json()["detail"] == "Čas se tog datuma ne održava."


def test_unknown_class_is_refused(client, started):
    response = cancel(client, started, MONDAY, class_session_id=0)

    assert response.status_code == 422
    assert response.json()["detail"] == "Čas nije u rasporedu ovog semestra."


def test_semester_that_is_not_started_has_no_occurrences(client, winter):
    response = cancel(client, winter, MONDAY, class_session_id=1)

    assert response.status_code == 409
    assert response.json()["detail"] == "Semestar nije pokrenut, pa nema termine po datumima."


def test_room_of_a_cancelled_occurrence_is_free_for_an_event(client, started, rooms):
    over_the_lecture = guest(rooms, start_slot=0, duration_slots=3)
    assert book(client, started, over_the_lecture).status_code == 409

    cancel(client, started, MONDAY)

    assert book(client, started, over_the_lecture).status_code == 201
    # U narednoj nedelji je predavanje i dalje tu.
    assert book(client, started, {**over_the_lecture, "date": "2026-10-19"}).status_code == 409


def test_restoring_returns_the_occurrence_and_is_logged(client, session, started):
    change = cancel(client, started, MONDAY, "Bolovanje").json()

    response = client.delete(f"/api/occurrence-changes/{change['id']}")

    assert response.status_code == 204
    schedule = week(client, started, MONDAY)
    assert len(schedule["placements"]) == 6
    assert schedule["pending"] == []
    log = session.scalars(select(ChangeLog).where(ChangeLog.action == "restore")).one()
    assert (log.entity, log.entity_id, log.details["original_date"]) == ("occurrence_change", change["id"], MONDAY)


def test_occurrence_cannot_be_restored_onto_an_event(client, started, rooms):
    change = cancel(client, started, MONDAY).json()
    book(client, started, guest(rooms, start_slot=2, duration_slots=1))

    response = client.delete(f"/api/occurrence-changes/{change['id']}")

    assert response.status_code == 409
    assert response.json()["detail"] == (
        "Termin ne može da se vrati: 12. 10. 2026. bi čas „Uvod u programiranje” i događaj "
        "„Gostujuće predavanje” bili u učionici Raf 6 u isto vreme. Prvo oslobodite taj termin."
    )
    assert [c["id"] for c in week(client, started, MONDAY)["pending"]] == [change["id"]]
    assert len(week(client, started, MONDAY)["placements"]) == 5


def test_occurrence_can_be_restored_beside_an_event(client, started, rooms):
    change = cancel(client, started, MONDAY).json()
    book(client, started, guest(rooms))

    assert client.delete(f"/api/occurrence-changes/{change['id']}").status_code == 204


def test_cancelled_occurrence_is_still_shown_after_its_day_becomes_non_teaching(client, started):
    change = cancel(client, started, MONDAY).json()
    add(client, started, {**ARMISTICE, "from_date": MONDAY, "to_date": MONDAY})

    assert week(client, started, MONDAY)["pending"] == [change]


def test_unknown_change_and_semester_are_not_found(client, started):
    assert client.delete("/api/occurrence-changes/0").status_code == 404
    assert client.get("/api/semesters/0/occurrence-changes").status_code == 404
    assert cancel(client, Semester(id=0), MONDAY, class_session_id=1).status_code == 404


def test_semester_with_cancelled_occurrences_cannot_be_stopped(client, started):
    cancel(client, started, MONDAY)

    response = client.delete(f"/api/semesters/{started.id}/start")

    assert response.status_code == 409
    assert response.json()["detail"] == (
        "Pokretanje ne može da se poništi dok semestar ima podatke vezane za datume: izmene termina (1)."
    )


def test_database_keeps_one_change_per_class_and_week(client, session, started):
    lecture = occurrence(client, started, MONDAY)
    cancel(client, started, MONDAY)
    session.add(
        OccurrenceChange(class_session_id=lecture["class_session_id"], week_start=MONDAY, original_date=MONDAY)
    )

    with pytest.raises(IntegrityError):
        session.flush()


@pytest.mark.parametrize(
    "values",
    [
        {"week_start": "2026-10-13"},
        {"new_date": "2026-10-20"},
        {"new_date": "2026-10-20", "new_start_slot": 0},
        {"new_start_slot": 0},
    ],
)
def test_database_refuses_a_week_that_does_not_start_on_monday_and_half_a_makeup(client, session, started, values):
    lecture = occurrence(client, started, MONDAY)
    change = {"week_start": MONDAY, "original_date": MONDAY, **values}
    session.add(OccurrenceChange(class_session_id=lecture["class_session_id"], **change))

    with pytest.raises(IntegrityError):
        session.flush()
