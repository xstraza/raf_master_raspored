"""Trajno pomeranje časa. Raspored je iz primera u test_schedule_import."""

import pytest
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.models import ChangeLog, PlacementChange, Semester
from tests.test_events import book, guest, rooms  # noqa: F401
from tests.test_makeups import (
    COMPILERS,
    DEMO,
    FRIDAY,
    MONDAY,
    NEXT_FRIDAY,
    NEXT_MONDAY,
    WEDNESDAY,
    cancel,
    make_up,
    occurrence,
)
from tests.test_non_teaching import ARMISTICE, add
from tests.test_schedule_weeks import started, week, winter  # noqa: F401

# Semestar traje od srede 7. 10. 2026. do utorka 12. 1. 2027. Kompajleri su petkom u slotovima 10–11 u Kolarcu 1.
THIRD_MONDAY, THIRD_WEDNESDAY, THIRD_FRIDAY = "2026-10-26", "2026-10-28", "2026-10-30"
FIRST_FRIDAY = "2026-10-09"


def move(client, semester: Semester, at: tuple[str, int], day: int, slot: int, room_id: int):
    """Trajno pomera čas koji je u terminu `at`, od nedelje tog termina."""
    body = {
        "class_session_id": occurrence(client, semester, at)["class_session_id"],
        "date": at[0],
        "day": day,
        "start_slot": slot,
        "room_id": room_id,
    }
    return client.post(f"/api/semesters/{semester.id}/placement-changes", json=body)


def compilers_in(client, semester: Semester, day: str) -> list[tuple[str, int, str]]:
    return [
        (p["date"], p["start_slot"], p["room"]["name"])
        for p in week(client, semester, day)["placements"]
        if p["course"]["name"].startswith("Kompajleri")
    ]


def test_class_moves_from_that_week_to_the_end_of_the_semester(client, started, rooms):
    response = move(client, started, (NEXT_FRIDAY, 10), 2, 3, rooms["Raf 12"])

    assert response.status_code == 201
    assert compilers_in(client, started, FIRST_FRIDAY) == [(FIRST_FRIDAY, 10, "Kolarac 1")]
    assert compilers_in(client, started, MONDAY) == [(FRIDAY, 10, "Kolarac 1")]
    assert compilers_in(client, started, NEXT_MONDAY) == [("2026-10-21", 3, "Raf 12")]
    assert compilers_in(client, started, "2027-01-04") == [("2027-01-06", 3, "Raf 12")]
    # Poslednja nedelja ima nastavu samo u ponedeljak i utorak.
    assert compilers_in(client, started, "2027-01-11") == []


def test_move_is_returned_listed_and_logged(client, session, started, rooms):
    compilers = occurrence(client, started, (NEXT_FRIDAY, 10))

    created = move(client, started, (NEXT_FRIDAY, 10), 2, 3, rooms["Raf 12"]).json()

    assert created == {
        "id": created["id"],
        "week_start": NEXT_MONDAY,
        "placement": {
            **compilers,
            "date": "2026-10-21",
            "day": 2,
            "start_slot": 3,
            "room": {"id": rooms["Raf 12"], "name": "Raf 12"},
        },
    }
    assert client.get(f"/api/semesters/{started.id}/placement-changes").json() == [created]
    assert week(client, started, MONDAY)["permanent"] == [created]
    log = session.scalars(select(ChangeLog).where(ChangeLog.entity == "placement_change")).one()
    assert (log.action, log.entity_id) == ("create", created["id"])
    assert log.details == {
        "class_session_id": compilers["class_session_id"],
        "week_start": NEXT_MONDAY,
        "day": 2,
        "start_slot": 3,
        "room_id": rooms["Raf 12"],
    }


def test_changing_only_the_room_is_a_permanent_move(client, started, rooms):
    assert move(client, started, (NEXT_FRIDAY, 10), 4, 10, rooms["Raf 12"]).status_code == 201

    assert compilers_in(client, started, MONDAY) == [(FRIDAY, 10, "Kolarac 1")]
    assert compilers_in(client, started, NEXT_MONDAY) == [(NEXT_FRIDAY, 10, "Raf 12")]


def test_second_move_applies_from_its_week_and_the_first_until_then(client, started, rooms):
    move(client, started, (NEXT_FRIDAY, 10), 2, 3, rooms["Raf 12"])

    response = move(client, started, ("2026-11-04", 3), 3, 0, rooms["Raf 6"])

    assert response.status_code == 201
    assert compilers_in(client, started, MONDAY) == [(FRIDAY, 10, "Kolarac 1")]
    assert compilers_in(client, started, NEXT_MONDAY) == [("2026-10-21", 3, "Raf 12")]
    assert compilers_in(client, started, THIRD_MONDAY) == [(THIRD_WEDNESDAY, 3, "Raf 12")]
    assert compilers_in(client, started, "2026-11-02") == [("2026-11-05", 0, "Raf 6")]
    assert compilers_in(client, started, "2026-12-14") == [("2026-12-17", 0, "Raf 6")]
    assert [m["week_start"] for m in week(client, started, MONDAY)["permanent"]] == [NEXT_MONDAY, "2026-11-02"]


def test_earlier_move_added_later_holds_only_until_the_next_one(client, started, rooms):
    move(client, started, (THIRD_FRIDAY, 10), 2, 3, rooms["Raf 12"])

    assert move(client, started, (FRIDAY, 10), 3, 0, rooms["Raf 6"]).status_code == 201

    assert compilers_in(client, started, MONDAY) == [("2026-10-15", 0, "Raf 6")]
    assert compilers_in(client, started, NEXT_MONDAY) == [("2026-10-22", 0, "Raf 6")]
    assert compilers_in(client, started, THIRD_MONDAY) == [(THIRD_WEDNESDAY, 3, "Raf 12")]


def test_moving_again_in_the_same_week_replaces_the_move(client, session, started, rooms):
    first = move(client, started, (NEXT_FRIDAY, 10), 2, 3, rooms["Raf 12"]).json()

    second = move(client, started, ("2026-10-21", 3), 3, 0, rooms["Raf 6"])

    assert second.status_code == 201
    assert second.json()["id"] == first["id"]
    assert compilers_in(client, started, NEXT_MONDAY) == [("2026-10-22", 0, "Raf 6")]
    assert len(week(client, started, MONDAY)["permanent"]) == 1
    log = session.scalars(select(ChangeLog).where(ChangeLog.action == "update")).one()
    assert (log.details["from"]["start_slot"], log.details["to"]["start_slot"]) == (3, 0)


def test_week_with_a_cancelled_occurrence_keeps_the_cancellation(client, started, rooms):
    change = cancel(client, started, (THIRD_FRIDAY, 10)).json()

    assert move(client, started, (NEXT_FRIDAY, 10), 2, 3, rooms["Raf 12"]).status_code == 201

    assert compilers_in(client, started, THIRD_MONDAY) == []
    pending = week(client, started, MONDAY)["pending"]
    original = pending[0]["original"]
    assert pending[0]["id"] == change["id"]
    assert (original["date"], original["start_slot"], original["room"]["name"]) == (THIRD_FRIDAY, 10, "Kolarac 1")
    assert compilers_in(client, started, "2026-11-02") == [("2026-11-04", 3, "Raf 12")]


def test_week_with_a_makeup_keeps_the_makeup(client, started, rooms):
    change = cancel(client, started, (THIRD_FRIDAY, 10)).json()
    make_up(client, change, "2026-10-27", 6, rooms["Raf 6"])

    assert move(client, started, (NEXT_FRIDAY, 10), 2, 3, rooms["Raf 12"]).status_code == 201

    assert compilers_in(client, started, THIRD_MONDAY) == [("2026-10-27", 6, "Raf 6")]


def test_cancelled_week_does_not_count_as_a_collision(client, started, rooms):
    # Demonstracije su sredom u slotu 8 u Raf 3. Otkazane su u nedelji u kojoj bi im se čas preklopio.
    cancel(client, started, ("2026-10-21", 8))

    response = move(client, started, (NEXT_FRIDAY, 10), 2, 7, rooms["Raf 3"])

    assert response.status_code == 409
    assert "21. 10. 2026." not in response.json()["detail"]
    assert "28. 10. 2026. sa časom „Uvod u programiranje” (učionica Raf 3)" in response.json()["detail"]


def test_collision_lists_every_date_and_saves_nothing(client, session, started, rooms):
    add(client, started, {**ARMISTICE, "from_date": "2026-10-26", "to_date": "2027-01-12"})

    response = move(client, started, (FRIDAY, 10), 0, 1, rooms["Raf 6"])

    assert response.status_code == 409
    assert response.json()["detail"] == (
        "Trajno pomeranje nije moguće. Čas bi se preklopio: "
        "12. 10. 2026. sa časom „Uvod u programiranje” (učionica Raf 6); "
        "19. 10. 2026. sa časom „Uvod u programiranje” (učionica Raf 6)."
    )
    assert session.scalars(select(PlacementChange)).all() == []
    assert compilers_in(client, started, MONDAY) == [(FRIDAY, 10, "Kolarac 1")]


def test_collision_with_a_teacher_or_group_in_another_room_is_refused(client, started, rooms):
    # Demonstracije drži Milić grupi 101, koja ponedeljkom u slotovima 0–2 ima predavanja.
    response = move(client, started, (WEDNESDAY, 8), 0, 2, rooms["Raf 12"])

    assert response.status_code == 409
    assert "12. 10. 2026. sa časom „Uvod u programiranje” (grupa 101)" in response.json()["detail"]


def test_collision_with_an_event_in_a_later_week_is_refused(client, started, rooms):
    book(client, started, {**guest(rooms), "date": NEXT_MONDAY})

    response = move(client, started, (FRIDAY, 10), 0, 4, rooms["Raf 6"])

    assert response.status_code == 409
    assert response.json()["detail"] == (
        "Trajno pomeranje nije moguće. Čas bi se preklopio: "
        "19. 10. 2026. sa događajem „Gostujuće predavanje” (učionica Raf 6)."
    )


def test_collision_with_a_makeup_in_a_later_week_is_refused(client, started, rooms):
    change = cancel(client, started, DEMO).json()
    make_up(client, change, NEXT_MONDAY, 4, rooms["Raf 6"])

    response = move(client, started, (FRIDAY, 10), 0, 4, rooms["Raf 6"])

    assert response.status_code == 409
    assert "19. 10. 2026. sa časom „Uvod u programiranje” (učionica Raf 6)" in response.json()["detail"]


def test_refused_replacement_keeps_the_previous_move(client, started, rooms):
    move(client, started, (NEXT_FRIDAY, 10), 2, 3, rooms["Raf 12"])

    assert move(client, started, ("2026-10-21", 3), 0, 1, rooms["Raf 6"]).status_code == 409

    assert compilers_in(client, started, NEXT_MONDAY) == [("2026-10-21", 3, "Raf 12")]


def test_event_and_makeup_are_refused_over_a_moved_class(client, started, rooms):
    move(client, started, (NEXT_FRIDAY, 10), 0, 4, rooms["Raf 6"])
    change = cancel(client, started, DEMO).json()

    assert book(client, started, {**guest(rooms), "date": NEXT_MONDAY}).status_code == 409
    assert book(client, started, guest(rooms)).status_code == 201
    assert make_up(client, change, NEXT_MONDAY, 5, rooms["Raf 6"]).status_code == 409
    # Stari termin petkom je od te nedelje slobodan.
    assert make_up(client, change, NEXT_FRIDAY, 10, rooms["Kolarac 1"]).status_code == 200


def test_moved_occurrence_can_be_cancelled_on_its_new_date(client, started, rooms):
    move(client, started, (NEXT_FRIDAY, 10), 2, 3, rooms["Raf 12"])
    session_id = occurrence(client, started, ("2026-10-21", 3))["class_session_id"]
    url = f"/api/semesters/{started.id}/occurrence-changes"

    assert client.post(url, json={"class_session_id": session_id, "date": NEXT_FRIDAY}).status_code == 422
    response = client.post(url, json={"class_session_id": session_id, "date": "2026-10-21"})

    assert response.status_code == 201
    original = response.json()["original"]
    assert (original["date"], original["start_slot"], original["room"]["name"]) == ("2026-10-21", 3, "Raf 12")


def test_deleting_a_move_returns_the_class_to_the_previous_rule(client, session, started, rooms):
    first = move(client, started, (NEXT_FRIDAY, 10), 2, 3, rooms["Raf 12"]).json()
    second = move(client, started, ("2026-11-04", 3), 3, 0, rooms["Raf 6"]).json()

    assert client.delete(f"/api/placement-changes/{second['id']}").status_code == 204
    assert compilers_in(client, started, "2026-11-02") == [("2026-11-04", 3, "Raf 12")]

    assert client.delete(f"/api/placement-changes/{first['id']}").status_code == 204
    assert compilers_in(client, started, NEXT_MONDAY) == [(NEXT_FRIDAY, 10, "Kolarac 1")]
    assert week(client, started, MONDAY)["permanent"] == []
    actions = session.scalars(select(ChangeLog.action).where(ChangeLog.entity == "placement_change")).all()
    assert sorted(actions) == ["create", "create", "delete", "delete"]


def test_move_cannot_be_deleted_when_the_old_slot_is_taken(client, started, rooms):
    created = move(client, started, (NEXT_FRIDAY, 10), 2, 3, rooms["Raf 12"]).json()
    taken = {"title": "Tribina", "date": THIRD_FRIDAY, "start_slot": 11, "duration_slots": 1, "room_id": rooms["Kolarac 1"]}
    assert book(client, started, taken).status_code == 201

    response = client.delete(f"/api/placement-changes/{created['id']}")

    assert response.status_code == 409
    assert response.json()["detail"] == (
        "Trajno pomeranje ne može da se obriše. Čas bi se preklopio: "
        "30. 10. 2026. sa događajem „Tribina” (učionica Kolarac 1)."
    )
    assert compilers_in(client, started, THIRD_MONDAY) == [(THIRD_WEDNESDAY, 3, "Raf 12")]


def test_start_cannot_be_undone_while_a_move_exists(client, started, rooms):
    created = move(client, started, (NEXT_FRIDAY, 10), 2, 3, rooms["Raf 12"]).json()

    response = client.delete(f"/api/semesters/{started.id}/start")

    assert response.status_code == 409
    assert response.json()["detail"] == (
        "Pokretanje ne može da se poništi dok semestar ima podatke vezane za datume: trajna pomeranja (1)."
    )
    client.delete(f"/api/placement-changes/{created['id']}")
    assert client.delete(f"/api/semesters/{started.id}/start").status_code == 200


@pytest.mark.parametrize(
    ("change", "detail"),
    [
        ({"date": "2026-09-30"}, "Datum mora da bude u nekoj nastavnoj nedelji semestra."),
        ({"date": "2027-01-18"}, "Datum mora da bude u nekoj nastavnoj nedelji semestra."),
        ({"day": 5}, "Dan nije radni dan semestra."),
        ({"start_slot": 11}, "Čas ne staje u dan od izabranog slota."),
        ({"room_id": 0}, "Učionica ne postoji."),
        ({"class_session_id": 0}, "Čas nije u rasporedu ovog semestra."),
    ],
)
def test_invalid_move_is_refused(client, started, rooms, change, detail):
    body = {
        "class_session_id": occurrence(client, started, COMPILERS)["class_session_id"],
        "date": FRIDAY,
        "day": 2,
        "start_slot": 3,
        "room_id": rooms["Raf 12"],
        **change,
    }

    response = client.post(f"/api/semesters/{started.id}/placement-changes", json=body)

    assert response.status_code == 422
    assert response.json()["detail"] == detail


def test_move_in_the_first_partial_week_is_allowed(client, started, rooms):
    # Nastava počinje u sredu 7. 10, pa ponedeljak te nedelje nije u semestru.
    assert move(client, started, (FIRST_FRIDAY, 10), 0, 4, rooms["Raf 6"]).status_code == 201

    assert compilers_in(client, started, FIRST_FRIDAY) == []
    assert compilers_in(client, started, MONDAY) == [(MONDAY, 4, "Raf 6")]


def test_semester_that_is_not_started_has_no_moves(client, winter):
    body = {"class_session_id": 1, "date": FRIDAY, "day": 2, "start_slot": 3, "room_id": 1}

    assert client.post(f"/api/semesters/{winter.id}/placement-changes", json=body).status_code == 409


def test_unknown_move_and_semester_are_not_found(client, started):
    assert client.delete("/api/placement-changes/0").status_code == 404
    assert client.get("/api/semesters/0/placement-changes").status_code == 404


def test_database_refuses_a_week_that_does_not_start_on_monday(session, started, rooms):
    from datetime import date

    from app.models import ClassSession

    class_session = session.scalars(select(ClassSession)).first()
    session.add(
        PlacementChange(
            class_session_id=class_session.id, week_start=date(2026, 10, 20), day=0, start_slot=0, room_id=rooms["Raf 6"]
        )
    )

    with pytest.raises(IntegrityError):
        session.flush()
