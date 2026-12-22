"""Nadoknada otkazanog termina. Raspored je iz primera u test_schedule_import."""

import pytest
from sqlalchemy import select

from app.models import ChangeLog, Semester
from tests.test_events import book, guest, rooms  # noqa: F401
from tests.test_non_teaching import ARMISTICE, add
from tests.test_schedule_weeks import started, week, winter  # noqa: F401

# Časovi iz primera, u nedelji od 12. 10. 2026:
# ponedeljak 12. 10: Uvod predavanja, Petrović, 101 i 102, Raf 6, slotovi 0–2
# utorak 13. 10: Uvod vežbe 1, Milić, 101 i ponovci, Raf 3, slotovi 0–1
# utorak 13. 10: Uvod vežbe 2, Milić, 102, Raf 3, slotovi 2–3
# sreda 14. 10: Uvod demonstracije, Milić, 101, Raf 3, slot 8
# četvrtak 15. 10: Crtanje, Osoba, 1d1 i 131, Raf 12, slotovi 4–6
# petak 16. 10: Kompajleri, Jovanović, 311, Kolarac 1, slotovi 10–11
MONDAY, TUESDAY, WEDNESDAY, THURSDAY, FRIDAY = (f"2026-10-{day}" for day in range(12, 17))
NEXT_MONDAY, NEXT_FRIDAY = "2026-10-19", "2026-10-23"
LECTURE, EXERCISES_1, EXERCISES_2, DEMO, DRAWING, COMPILERS = (
    (MONDAY, 0),
    (TUESDAY, 0),
    (TUESDAY, 2),
    (WEDNESDAY, 8),
    (THURSDAY, 4),
    (FRIDAY, 10),
)


def occurrence(client, semester: Semester, at: tuple[str, int]) -> dict:
    day, slot = at
    return next(p for p in week(client, semester, day)["placements"] if (p["date"], p["start_slot"]) == at)


def cancel(client, semester: Semester, at: tuple[str, int], makeup: dict | None = None):
    body = {"class_session_id": occurrence(client, semester, at)["class_session_id"], "date": at[0]}
    if makeup is not None:
        body["makeup"] = makeup
    return client.post(f"/api/semesters/{semester.id}/occurrence-changes", json=body)


def make_up(client, change: dict, day: str, slot: int, room_id: int):
    return client.put(
        f"/api/occurrence-changes/{change['id']}/makeup", json={"date": day, "start_slot": slot, "room_id": room_id}
    )


def in_week(client, semester: Semester, day: str) -> list[tuple[str, int, str, int | None]]:
    return [
        (p["date"], p["start_slot"], p["room"]["name"], p["change_id"])
        for p in week(client, semester, day)["placements"]
    ]


def test_makeup_is_scheduled_in_another_week_and_logged(client, session, started, rooms):
    compilers = occurrence(client, started, COMPILERS)
    change = cancel(client, started, COMPILERS).json()

    response = make_up(client, change, NEXT_MONDAY, 5, rooms["Raf 12"])

    assert response.status_code == 200
    makeup = response.json()["makeup"]
    assert makeup == {
        **compilers,
        "id": -change["id"],
        "change_id": change["id"],
        "original_date": FRIDAY,
        "date": NEXT_MONDAY,
        "day": 0,
        "start_slot": 5,
        "room": {"id": rooms["Raf 12"], "name": "Raf 12"},
    }
    assert response.json()["original"] == compilers
    log = session.scalars(select(ChangeLog).where(ChangeLog.action == "makeup")).one()
    assert log.details == {"from": None, "to": {"date": NEXT_MONDAY, "start_slot": 5, "room_id": rooms["Raf 12"]}}


def test_makeup_is_shown_in_its_week_beside_the_regular_class(client, started, rooms):
    change = cancel(client, started, COMPILERS).json()
    make_up(client, change, NEXT_MONDAY, 5, rooms["Raf 12"])

    assert (FRIDAY, 10, "Kolarac 1", None) not in in_week(client, started, MONDAY)
    next_week = in_week(client, started, NEXT_MONDAY)
    assert (NEXT_MONDAY, 5, "Raf 12", change["id"]) in next_week
    assert (NEXT_FRIDAY, 10, "Kolarac 1", None) in next_week
    assert len(next_week) == 7
    ids = [p["id"] for p in week(client, started, NEXT_MONDAY)["placements"]]
    assert len(set(ids)) == 7


def test_made_up_occurrence_no_longer_waits(client, started, rooms):
    change = cancel(client, started, COMPILERS).json()
    assert [c["id"] for c in week(client, started, MONDAY)["pending"]] == [change["id"]]

    make_up(client, change, NEXT_MONDAY, 5, rooms["Raf 12"])

    assert week(client, started, MONDAY)["pending"] == []
    listed = client.get(f"/api/semesters/{started.id}/occurrence-changes").json()
    assert [(c["id"], c["makeup"]["date"]) for c in listed] == [(change["id"], NEXT_MONDAY)]


def test_dragging_within_the_week_cancels_and_makes_up_in_one_step(client, session, started, rooms):
    makeup = {"date": WEDNESDAY, "start_slot": 2, "room_id": rooms["Kolarac 1"]}

    response = cancel(client, started, COMPILERS, makeup)

    assert response.status_code == 201
    change = response.json()
    assert (change["original"]["date"], change["makeup"]["date"], change["makeup"]["start_slot"]) == (FRIDAY, WEDNESDAY, 2)
    this_week = in_week(client, started, MONDAY)
    assert (WEDNESDAY, 2, "Kolarac 1", change["id"]) in this_week
    assert len(this_week) == 6
    assert week(client, started, MONDAY)["pending"] == []
    log = session.scalars(select(ChangeLog).where(ChangeLog.entity == "occurrence_change")).one()
    assert (log.action, log.details["makeup"]) == ("move", makeup)


def test_occurrence_may_move_onto_its_own_old_slot(client, started, rooms):
    makeup = {"date": FRIDAY, "start_slot": 9, "room_id": rooms["Kolarac 1"]}

    assert cancel(client, started, COMPILERS, makeup).status_code == 201


def test_nothing_is_cancelled_when_the_makeup_of_a_one_step_move_is_refused(client, started, rooms):
    makeup = {"date": MONDAY, "start_slot": 1, "room_id": rooms["Raf 6"]}

    response = cancel(client, started, COMPILERS, makeup)

    assert response.status_code == 409
    assert len(in_week(client, started, MONDAY)) == 6
    assert client.get(f"/api/semesters/{started.id}/occurrence-changes").json() == []


def test_makeup_in_a_room_taken_by_a_class_is_refused(client, started, rooms):
    change = cancel(client, started, COMPILERS).json()

    response = make_up(client, change, MONDAY, 1, rooms["Raf 6"])

    assert response.status_code == 409
    assert response.json()["detail"] == (
        "Termin je zauzet. Nadoknada se preklapa sa časom „Uvod u programiranje” (učionica Raf 6)."
    )
    assert [c["id"] for c in week(client, started, MONDAY)["pending"]] == [change["id"]]


def test_makeup_while_the_teacher_is_busy_is_refused(client, started, rooms):
    # Vežbe 2 drži Milić, koji u sredu u slotu 8 drži demonstracije.
    change = cancel(client, started, EXERCISES_2).json()

    response = make_up(client, change, WEDNESDAY, 7, rooms["Raf 12"])

    assert response.status_code == 409
    assert "Nadoknada se preklapa sa časom „Uvod u programiranje” (nastavnik " in response.json()["detail"]
    assert "Milić)" in response.json()["detail"]


def test_makeup_while_a_group_is_busy_is_refused(client, started, rooms):
    # Demonstracije sluša grupa 101, koja u ponedeljak u slotovima 0–2 ima predavanje kod drugog nastavnika.
    change = cancel(client, started, DEMO).json()

    response = make_up(client, change, MONDAY, 2, rooms["Raf 12"])

    assert response.status_code == 409
    assert response.json()["detail"] == (
        "Termin je zauzet. Nadoknada se preklapa sa časom „Uvod u programiranje” (grupa 101)."
    )


def test_makeup_may_start_when_the_busy_slot_ends(client, started, rooms):
    change = cancel(client, started, DEMO).json()

    assert make_up(client, change, MONDAY, 3, rooms["Raf 6"]).status_code == 200


def test_makeup_cannot_overlap_the_same_class_in_another_week(client, started, rooms):
    change = cancel(client, started, COMPILERS).json()

    response = make_up(client, change, NEXT_FRIDAY, 9, rooms["Raf 12"])

    assert response.status_code == 409
    assert "„Kompajleri (Prevodioci)” (nastavnik " in response.json()["detail"]


def test_makeup_over_an_event_is_refused(client, started, rooms):
    book(client, started, guest(rooms))
    change = cancel(client, started, COMPILERS).json()

    response = make_up(client, change, MONDAY, 4, rooms["Raf 6"])

    assert response.status_code == 409
    assert response.json()["detail"] == (
        "Učionica je zauzeta. Nadoknada se preklapa sa događajem „Gostujuće predavanje”."
    )
    assert make_up(client, change, MONDAY, 5, rooms["Raf 6"]).status_code == 200


def test_event_over_a_makeup_is_refused(client, started, rooms):
    change = cancel(client, started, COMPILERS).json()
    make_up(client, change, MONDAY, 4, rooms["Raf 6"])

    response = book(client, started, guest(rooms))

    assert response.status_code == 409
    assert response.json()["detail"] == (
        "Učionica je zauzeta. Događaj se preklapa sa časom „Kompajleri (Prevodioci)”."
    )


def test_two_makeups_cannot_take_the_same_room(client, started, rooms):
    first = cancel(client, started, COMPILERS).json()
    second = cancel(client, started, DRAWING).json()
    make_up(client, first, NEXT_MONDAY, 5, rooms["Raf 12"])

    response = make_up(client, second, NEXT_MONDAY, 6, rooms["Raf 12"])

    assert response.status_code == 409
    assert response.json()["detail"] == (
        "Termin je zauzet. Nadoknada se preklapa sa časom „Kompajleri (Prevodioci)” (učionica Raf 12)."
    )
    assert make_up(client, second, NEXT_MONDAY, 7, rooms["Raf 12"]).status_code == 200


def test_makeup_can_be_moved_and_may_overlap_its_own_old_slot(client, session, started, rooms):
    change = cancel(client, started, COMPILERS).json()
    make_up(client, change, NEXT_MONDAY, 5, rooms["Raf 12"])

    response = make_up(client, change, NEXT_MONDAY, 6, rooms["Raf 12"])

    assert response.status_code == 200
    assert in_week(client, started, NEXT_MONDAY).count((NEXT_MONDAY, 6, "Raf 12", change["id"])) == 1
    assert len(in_week(client, started, NEXT_MONDAY)) == 7
    last = session.scalars(select(ChangeLog).where(ChangeLog.action == "makeup").order_by(ChangeLog.id.desc())).first()
    assert (last.details["from"]["start_slot"], last.details["to"]["start_slot"]) == (5, 6)


def test_makeup_may_be_on_a_non_teaching_day(client, started, rooms):
    add(client, started, {**ARMISTICE, "from_date": NEXT_MONDAY, "to_date": NEXT_MONDAY})
    change = cancel(client, started, COMPILERS).json()

    assert make_up(client, change, NEXT_MONDAY, 0, rooms["Raf 6"]).status_code == 200
    assert in_week(client, started, NEXT_MONDAY)[0] == (NEXT_MONDAY, 0, "Raf 6", change["id"])


@pytest.mark.parametrize(
    ("day", "slot", "detail"),
    [
        ("2026-10-06", 0, "Datum mora da bude između prvog i poslednjeg dana nastave."),
        ("2027-01-13", 0, "Datum mora da bude između prvog i poslednjeg dana nastave."),
        ("2026-10-17", 0, "Dan nije radni dan semestra."),
        (MONDAY, 11, "Čas ne staje u dan od izabranog slota."),
    ],
)
def test_makeup_outside_the_semester_or_the_grid_is_refused(client, started, rooms, day, slot, detail):
    change = cancel(client, started, COMPILERS).json()

    response = make_up(client, change, day, slot, rooms["Raf 12"])

    assert response.status_code == 422
    assert response.json()["detail"] == detail


def test_makeup_in_an_unknown_room_is_refused(client, started):
    change = cancel(client, started, COMPILERS).json()

    response = make_up(client, change, NEXT_MONDAY, 5, 0)

    assert response.status_code == 422
    assert response.json()["detail"] == "Učionica ne postoji."


def test_removing_the_makeup_returns_the_occurrence_to_waiting(client, started, rooms):
    change = cancel(client, started, COMPILERS).json()
    make_up(client, change, NEXT_MONDAY, 5, rooms["Raf 12"])

    response = client.delete(f"/api/occurrence-changes/{change['id']}/makeup")

    assert response.status_code == 200
    assert response.json()["makeup"] is None
    assert len(in_week(client, started, NEXT_MONDAY)) == 6
    assert [c["id"] for c in week(client, started, MONDAY)["pending"]] == [change["id"]]
    assert client.delete(f"/api/occurrence-changes/{change['id']}/makeup").status_code == 409


def test_restoring_removes_the_makeup_too(client, started, rooms):
    change = cancel(client, started, COMPILERS).json()
    make_up(client, change, NEXT_MONDAY, 5, rooms["Raf 12"])

    assert client.delete(f"/api/occurrence-changes/{change['id']}").status_code == 204

    assert (FRIDAY, 10, "Kolarac 1", None) in in_week(client, started, MONDAY)
    assert len(in_week(client, started, NEXT_MONDAY)) == 6


def test_occurrence_cannot_be_restored_onto_another_makeup(client, started, rooms):
    compilers = cancel(client, started, COMPILERS).json()
    drawing = cancel(client, started, DRAWING).json()
    assert make_up(client, drawing, FRIDAY, 9, rooms["Kolarac 1"]).status_code == 200

    response = client.delete(f"/api/occurrence-changes/{compilers['id']}")

    assert response.status_code == 409
    assert response.json()["detail"] == (
        "Termin ne može da se vrati: 16. 10. 2026. bi časovi „Crtanje” i "
        "„Kompajleri (Prevodioci)” bili u isto vreme, a dele: učionica Kolarac 1. Prvo oslobodite taj termin."
    )
    assert len(client.get(f"/api/semesters/{started.id}/occurrence-changes").json()) == 2


def test_non_teaching_day_cannot_become_a_teaching_day_onto_a_makeup(client, started, rooms):
    period = add(client, started, {**ARMISTICE, "from_date": NEXT_MONDAY, "to_date": NEXT_MONDAY}).json()
    change = cancel(client, started, COMPILERS).json()
    make_up(client, change, NEXT_MONDAY, 1, rooms["Raf 6"])

    response = client.delete(f"/api/non-teaching-periods/{period['id']}")

    assert response.status_code == 409
    assert "bili u isto vreme, a dele: učionica Raf 6" in response.json()["detail"]


def test_unknown_change_is_not_found(client, started, rooms):
    assert make_up(client, {"id": 0}, NEXT_MONDAY, 5, rooms["Raf 12"]).status_code == 404
    assert client.delete("/api/occurrence-changes/0/makeup").status_code == 404
