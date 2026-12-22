"""Događaji u učionicama. Raspored je iz primera u test_schedule_import."""

import pytest
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models import ChangeLog, Event, Room, Semester
from tests.test_non_teaching import ARMISTICE, add
from tests.test_schedule_weeks import END, START, started, week, winter  # noqa: F401

# Časovi iz primera, u nedelji od 12. 10. 2026:
# ponedeljak 12. 10: Uvod predavanja, Raf 6, slotovi 0–2
# utorak 13. 10: Uvod vežbe, Raf 3, slotovi 0–1 i 2–3
# sreda 14. 10: Uvod demonstracije, Raf 3, slot 8
# četvrtak 15. 10: Crtanje, Raf 12, slotovi 4–6
# petak 16. 10: Kompajleri, Kolarac 1, slotovi 10–11
MONDAY, WEDNESDAY = "2026-10-12", "2026-10-14"


@pytest.fixture
def rooms(session: Session, started) -> dict[str, int]:
    return {room.name: room.id for room in session.scalars(select(Room))}


def guest(rooms: dict[str, int], **changes) -> dict:
    """Gostujuće predavanje u ponedeljak u Raf 6, posle predavanja koje traje do slota 3."""
    return {
        "title": "Gostujuće predavanje",
        "date": MONDAY,
        "start_slot": 3,
        "duration_slots": 2,
        "room_id": rooms["Raf 6"],
        **changes,
    }


def book(client, semester: Semester, event: dict):
    return client.post(f"/api/semesters/{semester.id}/events", json=event)


def test_event_is_booked_and_logged(client, session, started, rooms):
    response = book(client, started, guest(rooms))

    assert response.status_code == 201
    event = response.json()
    assert event == {
        "id": event["id"],
        "title": "Gostujuće predavanje",
        "date": MONDAY,
        "day": 0,
        "start_slot": 3,
        "duration_slots": 2,
        "room": {"id": rooms["Raf 6"], "name": "Raf 6"},
    }
    log = session.scalars(select(ChangeLog).where(ChangeLog.entity == "event")).one()
    assert (log.entity_id, log.action, log.details) == (event["id"], "create", guest(rooms))


def test_event_is_in_the_schedule_of_its_week_only(client, started, rooms):
    event = book(client, started, guest(rooms)).json()

    assert week(client, started, WEDNESDAY)["events"] == [event]
    assert week(client, started, "2026-10-19")["events"] == []
    assert client.get(f"/api/semesters/{started.id}/schedule").json()["events"] == []
    assert len(week(client, started, WEDNESDAY)["placements"]) == 6


def test_events_are_listed_by_date_and_can_be_narrowed_to_a_week(client, started, rooms):
    book(client, started, guest(rooms, title="Kasniji", date="2026-11-02"))
    book(client, started, guest(rooms, title="Raniji"))
    url = f"/api/semesters/{started.id}/events"

    assert [e["title"] for e in client.get(url).json()] == ["Raniji", "Kasniji"]
    assert [e["title"] for e in client.get(url, params={"week": "2026-11-05"}).json()] == ["Kasniji"]


@pytest.mark.parametrize(("start_slot", "duration"), [(0, 1), (2, 1), (2, 4), (0, 12), (1, 1)])
def test_event_over_a_class_in_the_same_room_is_refused(client, started, rooms, start_slot, duration):
    response = book(client, started, guest(rooms, start_slot=start_slot, duration_slots=duration))

    assert response.status_code == 409
    assert response.json()["detail"] == (
        "Učionica je zauzeta. Događaj se preklapa sa časom „Uvod u programiranje”."
    )
    assert client.get(f"/api/semesters/{started.id}/events").json() == []


def test_event_may_use_another_room_while_a_class_runs(client, started, rooms):
    assert book(client, started, guest(rooms, start_slot=0, room_id=rooms["Raf 3"])).status_code == 201


def test_event_may_start_when_a_class_ends_and_end_when_one_starts(client, started, rooms):
    # Vežbe u utorak u Raf 3 zauzimaju slotove 0–3.
    after = guest(rooms, date="2026-10-13", start_slot=4, room_id=rooms["Raf 3"])
    # Demonstracije u sredu u Raf 3 počinju u slotu 8.
    before = guest(rooms, date=WEDNESDAY, start_slot=6, room_id=rooms["Raf 3"])

    assert book(client, started, after).status_code == 201
    assert book(client, started, before).status_code == 201


def test_event_over_another_event_is_refused(client, started, rooms):
    book(client, started, guest(rooms))

    response = book(client, started, guest(rooms, title="Proslava", start_slot=4, duration_slots=3))

    assert response.status_code == 409
    assert response.json()["detail"] == (
        "Učionica je zauzeta. Događaj se preklapa sa događajem „Gostujuće predavanje”."
    )


def test_two_events_may_share_a_slot_in_different_rooms_and_a_room_on_different_days(client, started, rooms):
    book(client, started, guest(rooms))

    assert book(client, started, guest(rooms, room_id=rooms["Raf 12"])).status_code == 201
    assert book(client, started, guest(rooms, date="2026-10-19")).status_code == 201


def test_event_may_last_all_day_in_a_free_room(client, started, rooms):
    response = book(client, started, guest(rooms, date=WEDNESDAY, start_slot=0, duration_slots=12))

    assert response.status_code == 201
    assert response.json()["duration_slots"] == 12


def test_event_must_fit_in_the_day(client, started, rooms):
    response = book(client, started, guest(rooms, start_slot=11, duration_slots=2))

    assert response.status_code == 422
    assert response.json()["detail"] == "Događaj ne staje u dan od izabranog slota."


@pytest.mark.parametrize("day", ["2026-10-06", "2027-01-13", "2026-09-01"])
def test_event_outside_the_semester_is_refused(client, started, rooms, day):
    response = book(client, started, guest(rooms, date=day))

    assert response.status_code == 422
    assert response.json()["detail"] == "Datum mora da bude između prvog i poslednjeg dana nastave."


def test_event_may_be_on_the_first_and_the_last_day(client, started, rooms):
    assert book(client, started, guest(rooms, date=START, room_id=rooms["Raf 12"])).status_code == 201
    assert book(client, started, guest(rooms, date=END, room_id=rooms["Raf 12"])).status_code == 201


def test_event_on_a_day_that_is_not_a_working_day_is_refused(client, started, rooms):
    response = book(client, started, guest(rooms, date="2026-10-17"))

    assert response.status_code == 422
    assert response.json()["detail"] == "Dan nije radni dan semestra."


@pytest.mark.parametrize(
    "changes",
    [{"title": " "}, {"duration_slots": 0}, {"start_slot": -1}, {"date": "sutra"}, {"room_id": None}],
)
def test_event_with_invalid_values_is_refused(client, started, rooms, changes):
    assert book(client, started, guest(rooms, **changes)).status_code == 422


def test_event_in_an_unknown_room_is_refused(client, started, rooms):
    response = book(client, started, guest(rooms, room_id=0))

    assert response.status_code == 422
    assert response.json()["detail"] == "Učionica ne postoji."


def test_semester_that_is_not_started_has_no_events(client, session, winter):
    room = session.scalars(select(Room.id)).first()

    response = book(client, winter, guest({"Raf 6": room}))

    assert response.status_code == 409
    assert response.json()["detail"] == "Semestar nije pokrenut, pa nema događaje."


def test_event_may_take_the_room_of_a_class_on_a_non_teaching_day(client, started, rooms):
    add(client, started, {**ARMISTICE, "from_date": MONDAY, "to_date": MONDAY})

    assert book(client, started, guest(rooms, start_slot=0, duration_slots=3)).status_code == 201


def test_event_can_be_moved_and_the_change_is_logged(client, session, started, rooms):
    event = book(client, started, guest(rooms)).json()

    response = client.patch(f"/api/events/{event['id']}", json={"date": WEDNESDAY, "start_slot": 0})

    assert response.status_code == 200
    assert response.json() == {**event, "date": WEDNESDAY, "day": 2, "start_slot": 0}
    log = session.scalars(select(ChangeLog).where(ChangeLog.action == "update")).one()
    assert log.details == {"from": guest(rooms), "to": guest(rooms, date=WEDNESDAY, start_slot=0)}


def test_event_does_not_collide_with_itself_when_it_is_changed(client, started, rooms):
    event = book(client, started, guest(rooms)).json()

    response = client.patch(f"/api/events/{event['id']}", json={"duration_slots": 3, "title": "Duže"})

    assert response.status_code == 200
    assert (response.json()["title"], response.json()["duration_slots"]) == ("Duže", 3)


def test_changed_event_is_checked_like_a_new_one(client, started, rooms):
    book(client, started, guest(rooms, title="Proslava", start_slot=6))
    event = book(client, started, guest(rooms)).json()
    url = f"/api/events/{event['id']}"

    assert client.patch(url, json={"start_slot": 2}).status_code == 409
    assert client.patch(url, json={"duration_slots": 4}).status_code == 409
    assert client.patch(url, json={"date": "2026-10-17"}).status_code == 422
    assert client.patch(url, json={"start_slot": 11}).status_code == 422
    assert client.patch(url, json={"room_id": 0}).status_code == 422
    assert client.patch(url, json={"title": ""}).status_code == 422
    assert client.get(f"/api/semesters/{started.id}/events").json()[0] == event


def test_event_can_be_deleted_and_the_room_is_free_again(client, session, started, rooms):
    event = book(client, started, guest(rooms)).json()

    assert client.delete(f"/api/events/{event['id']}").status_code == 204

    assert week(client, started, MONDAY)["events"] == []
    assert book(client, started, guest(rooms, title="Drugi")).status_code == 201
    log = session.scalars(select(ChangeLog).where(ChangeLog.action == "delete")).one()
    assert (log.entity, log.entity_id, log.details) == ("event", event["id"], guest(rooms))


def test_unknown_event_and_semester_are_not_found(client, started, rooms):
    assert client.patch("/api/events/0", json={"title": "Nema"}).status_code == 404
    assert client.delete("/api/events/0").status_code == 404
    assert client.get("/api/semesters/0/events").status_code == 404
    assert book(client, Semester(id=0), guest(rooms)).status_code == 404


def test_semester_with_events_cannot_be_stopped(client, started, rooms):
    book(client, started, guest(rooms))

    response = client.delete(f"/api/semesters/{started.id}/start")

    assert response.status_code == 409
    assert response.json()["detail"] == (
        "Pokretanje ne može da se poništi dok semestar ima podatke vezane za datume: događaji (1)."
    )


def test_non_teaching_period_cannot_be_removed_when_a_class_would_return_onto_an_event(client, started, rooms):
    period = add(client, started, {**ARMISTICE, "from_date": MONDAY, "to_date": MONDAY}).json()
    book(client, started, guest(rooms, start_slot=1, duration_slots=1))

    response = client.delete(f"/api/non-teaching-periods/{period['id']}")

    assert response.status_code == 409
    assert response.json()["detail"] == (
        "Period ne može da se skrati ni ukloni: 12. 10. 2026. bi čas „Uvod u programiranje” i događaj "
        "„Gostujuće predavanje” bili u učionici Raf 6 u isto vreme. Prvo pomerite ili obrišite događaj."
    )
    assert [p["id"] for p in client.get(f"/api/semesters/{started.id}/non-teaching-periods").json()] == [period["id"]]
    assert week(client, started, MONDAY)["week"]["days"][0]["non_teaching"] == "Dan primirja"


def test_non_teaching_period_cannot_be_shortened_onto_an_event(client, started, rooms):
    period = add(client, started, {**ARMISTICE, "from_date": MONDAY, "to_date": "2026-10-13"}).json()
    book(client, started, guest(rooms, start_slot=1, duration_slots=1))
    url = f"/api/non-teaching-periods/{period['id']}"

    assert client.patch(url, json={"from_date": "2026-10-13"}).status_code == 409
    assert client.get(f"/api/semesters/{started.id}/non-teaching-periods").json() == [period]
    # Utorak nema događaj, pa može da postane radni dan.
    assert client.patch(url, json={"to_date": MONDAY}).status_code == 200


def test_non_teaching_period_can_be_removed_when_the_event_is_beside_the_class(client, started, rooms):
    period = add(client, started, {**ARMISTICE, "from_date": MONDAY, "to_date": MONDAY}).json()
    book(client, started, guest(rooms))
    book(client, started, guest(rooms, start_slot=0, room_id=rooms["Raf 3"]))

    assert client.delete(f"/api/non-teaching-periods/{period['id']}").status_code == 204
    assert len(week(client, started, MONDAY)["placements"]) == 6


def test_deleting_a_semester_deletes_its_events(client, session, started, rooms):
    book(client, started, guest(rooms))
    session.expire_all()

    session.delete(session.get(Semester, started.id))
    session.flush()

    assert session.scalars(select(Event)).all() == []


@pytest.mark.parametrize("values", [{"duration_slots": 0}, {"start_slot": -1}])
def test_database_refuses_an_event_outside_the_grid(session, started, rooms, values):
    event = {"title": "Proslava", "date": "2026-10-12", "start_slot": 0, "duration_slots": 1, **values}
    session.add(Event(semester_id=started.id, room_id=rooms["Raf 6"], **event))

    with pytest.raises(IntegrityError):
        session.flush()
