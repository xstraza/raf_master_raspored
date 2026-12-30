"""Ručno pomeranje časa preko API-ja. Raspored je iz primera u test_schedule_import."""

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.importing.convert import convert
from app.importing.loader import load
from app.importing.schedule_reader import parse_schedule
from app.models import ChangeLog, Placement, Room, Teacher
from tests.test_schedule_import import RECORDS, ROWS, YEAR

# Časovi iz primera, sa terminima posle uvoza:
# Uvod predavanja: Petrović, 101 i 102, Raf 6, ponedeljak 0–3
# Uvod vežbe 1: Milić, 101 i ponovci, Raf 3, utorak 0–2
# Uvod vežbe 2: Milić, 102, Raf 3, utorak 2–4
# Uvod demonstracije: Milić, 101, Raf 3, sreda 8–9
# Crtanje: Osoba, 1d1 i 131, Raf 12, četvrtak 4–7
# Kompajleri: Jovanović, 311, Kolarac 1, petak 10–12


@pytest.fixture
def placements(session: Session) -> dict[tuple[int, int], Placement]:
    """Smeštaji uvezenog rasporeda, po početnom terminu."""
    load(session, parse_schedule(convert(ROWS, RECORDS)[0]), YEAR)
    return {(p.day, p.start_slot): p for p in session.scalars(select(Placement))}


LECTURE, EXERCISES_1, EXERCISES_2, DEMO, DRAWING, COMPILERS = (0, 0), (1, 0), (1, 2), (2, 8), (3, 4), (4, 10)


def move(client, placement: Placement, day: int, start_slot: int, room: Room | None = None):
    body = {"day": day, "start_slot": start_slot}
    if room is not None:
        body["room_id"] = room.id
    return client.patch(f"/api/placements/{placement.id}", json=body)


def room(session: Session, name: str) -> Room:
    return session.scalars(select(Room).where(Room.name == name)).one()


def test_class_moves_to_a_free_slot_and_the_move_is_logged(client, session, placements):
    compilers = placements[COMPILERS]

    response = move(client, compilers, 0, 5)

    assert response.status_code == 200
    body = response.json()
    assert (body["id"], body["day"], body["start_slot"], body["duration_slots"]) == (compilers.id, 0, 5, 2)
    assert body["course"]["name"] == "Kompajleri (Prevodioci)"
    assert body["room"]["name"] == "Kolarac 1"
    session.refresh(compilers)
    assert (compilers.day, compilers.start_slot) == (0, 5)
    log = session.scalars(select(ChangeLog)).one()
    assert (log.entity, log.entity_id, log.action, log.user_id) == ("placement", compilers.id, "move", None)
    room = compilers.room_id
    assert log.details == {
        "from": {"day": 4, "start_slot": 10, "room_id": room},
        "to": {"day": 0, "start_slot": 5, "room_id": room},
    }


def test_class_may_overlap_its_own_old_slot(client, placements):
    assert move(client, placements[COMPILERS], 4, 9).status_code == 200


def test_class_may_end_where_a_busy_slot_begins(client, placements):
    # Vežbe 2 i predavanja dele grupu 102. Predavanja se završavaju u slotu 3.
    assert move(client, placements[EXERCISES_2], 0, 3).status_code == 200


def test_slot_taken_by_a_shared_group_is_refused(client, session, placements):
    lecture = placements[LECTURE]

    response = move(client, lecture, 1, 1)

    assert response.status_code == 409
    assert response.json()["detail"] == "Termin je zauzet. Preklapa se sa časom „Uvod u programiranje”."
    session.refresh(lecture)
    assert (lecture.day, lecture.start_slot) == (0, 0)
    assert session.scalars(select(ChangeLog)).all() == []


def test_slot_taken_by_the_same_teacher_is_refused(client, session, placements):
    compilers = placements[COMPILERS]
    compilers.class_session.teacher = session.scalars(select(Teacher).where(Teacher.last_name == "Milić")).one()
    session.flush()

    assert move(client, compilers, 1, 0).status_code == 409


def test_slot_taken_in_the_same_room_is_refused(client, session, placements):
    drawing = placements[DRAWING]
    drawing.room = room(session, "Raf 3")
    session.flush()

    assert move(client, drawing, 1, 0).status_code == 409


def test_unrelated_class_in_the_same_slot_is_allowed(client, placements):
    assert move(client, placements[DRAWING], 1, 0).status_code == 200


@pytest.mark.parametrize(
    ("day", "start_slot", "detail"),
    [
        (5, 0, "Dan nije radni dan semestra."),
        (4, 11, "Čas ne staje u dan od izabranog slota."),
    ],
)
def test_slot_outside_the_grid_is_rejected(client, placements, day, start_slot, detail):
    response = move(client, placements[COMPILERS], day, start_slot)

    assert response.status_code == 422
    assert response.json()["detail"] == detail


@pytest.mark.parametrize("body", [{"day": 7, "start_slot": 0}, {"day": 0, "start_slot": -1}, {"day": 0}])
def test_malformed_move_is_rejected(client, placements, body):
    assert client.patch(f"/api/placements/{placements[COMPILERS].id}", json=body).status_code == 422


def test_unknown_placement_is_not_found(client):
    assert client.patch("/api/placements/999999", json={"day": 0, "start_slot": 0}).status_code == 404


def test_class_moves_to_another_room_when_its_own_is_taken(client, session, placements):
    # Crtanje u utorak 0–3 bi delilo Raf 3 sa vežbama, pa ide u slobodnu učionicu.
    drawing = placements[DRAWING]
    drawing.room = room(session, "Raf 3")
    session.flush()
    raf_6 = room(session, "Raf 6")

    response = move(client, drawing, 1, 0, raf_6)

    assert response.status_code == 200
    assert response.json()["room"] == {"id": raf_6.id, "name": "Raf 6"}
    session.refresh(drawing)
    assert (drawing.day, drawing.start_slot, drawing.room_id) == (1, 0, raf_6.id)
    log = session.scalars(select(ChangeLog)).one()
    assert (log.details["from"]["room_id"], log.details["to"]["room_id"]) == (room(session, "Raf 3").id, raf_6.id)


def test_room_taken_in_the_new_slot_is_refused(client, session, placements):
    # Raf 3 je u utorak 0–4 zauzeta vežbama.
    assert move(client, placements[COMPILERS], 1, 0, room(session, "Raf 3")).status_code == 409


def test_room_can_change_without_changing_the_slot(client, session, placements):
    compilers = placements[COMPILERS]

    response = move(client, compilers, 4, 10, room(session, "Raf 12"))

    assert response.status_code == 200
    assert response.json()["room"]["name"] == "Raf 12"


def test_unknown_room_is_rejected(client, placements):
    response = client.patch(
        f"/api/placements/{placements[COMPILERS].id}", json={"day": 0, "start_slot": 0, "room_id": 999999}
    )

    assert response.status_code == 422
    assert response.json()["detail"] == "Učionica ne postoji."


# Zaključavanje


def lock(client, placement: Placement, locked: bool = True):
    return client.patch(f"/api/placements/{placement.id}/lock", json={"locked": locked})


def test_placement_is_locked_and_unlocked_and_both_are_logged(client, session, placements):
    compilers = placements[COMPILERS]
    assert client.get(f"/api/semesters/{compilers.schedule_version.semester_id}/schedule").json()["placements"][0]["locked"] is False

    locked = lock(client, compilers)
    unlocked = lock(client, compilers, False)

    assert (locked.status_code, locked.json()["locked"]) == (200, True)
    assert (unlocked.status_code, unlocked.json()["locked"]) == (200, False)
    assert (locked.json()["day"], locked.json()["start_slot"]) == (4, 10)
    session.refresh(compilers)
    assert compilers.locked is False
    where = {"day": 4, "start_slot": 10, "room_id": compilers.room_id}
    logged = session.scalars(select(ChangeLog).order_by(ChangeLog.id)).all()
    assert [(log.entity, log.entity_id, log.action, log.details) for log in logged] == [
        ("placement", compilers.id, "lock", where),
        ("placement", compilers.id, "unlock", where),
    ]
    assert logged[0].subject == "Kompajleri (Prevodioci), predavanja, Jovanović"


def test_locking_a_locked_placement_changes_nothing(client, session, placements):
    lock(client, placements[COMPILERS])

    assert lock(client, placements[COMPILERS]).json()["locked"] is True
    assert len(session.scalars(select(ChangeLog)).all()) == 1


def test_locked_placement_is_shown_as_locked_in_the_schedule(client, placements):
    compilers = placements[COMPILERS]
    lock(client, compilers)

    shown = client.get(f"/api/semesters/{compilers.schedule_version.semester_id}/schedule").json()["placements"]

    assert [p["id"] for p in shown if p["locked"]] == [compilers.id]


def test_locked_placement_is_not_moved_until_it_is_unlocked(client, session, placements):
    compilers = placements[COMPILERS]
    lock(client, compilers)

    refused = move(client, compilers, 0, 5)

    assert refused.status_code == 409
    assert refused.json()["detail"] == "Čas je zaključan. Otključajte ga pre pomeranja."
    session.refresh(compilers)
    assert (compilers.day, compilers.start_slot) == (4, 10)

    lock(client, compilers, False)
    assert move(client, compilers, 0, 5).status_code == 200


def test_other_classes_move_around_a_locked_one(client, placements):
    lock(client, placements[COMPILERS])

    assert move(client, placements[DRAWING], 0, 5).status_code == 200


def test_lock_of_unknown_placement_is_not_found_and_bad_body_is_rejected(client, placements):
    assert client.patch("/api/placements/999999/lock", json={"locked": True}).status_code == 404
    assert client.patch(f"/api/placements/{placements[COMPILERS].id}/lock", json={}).status_code == 422
    assert client.patch(f"/api/placements/{placements[COMPILERS].id}/lock", json={"locked": True, "day": 1}).status_code == 422


def test_placement_of_a_started_semester_is_not_locked(client, session, placements):
    compilers = placements[COMPILERS]
    semester_id = compilers.schedule_version.semester_id
    start = client.post(f"/api/semesters/{semester_id}/start", json={"start_date": "2026-10-05", "end_date": "2027-01-15"})
    assert start.status_code == 200

    response = lock(client, compilers)

    assert response.status_code == 409
    assert response.json()["detail"] == "Semestar je pokrenut, pa se tipska nedelja više ne menja."
    session.refresh(compilers)
    assert compilers.locked is False
