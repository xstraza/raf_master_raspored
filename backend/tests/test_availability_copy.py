"""Preuzimanje dostupnosti nastavnika iz drugog semestra."""

import pytest
from sqlalchemy import select

from app.models import ChangeLog, Semester, Teacher, Term
from tests.test_schedule_weeks import winter  # noqa: F401

GRID = {
    "unavailable": [[0, 0], [0, 1]],
    "avoid": [[4, 0]],
    "prefer": [[1, 6]],
    "avoid_priority": 2,
    "prefer_priority": 5,
    "note": "Mogu posle 15h.",
}


@pytest.fixture
def summer(session, winter) -> Semester:
    return session.scalars(select(Semester).where(Semester.term == Term.SUMMER)).one()


@pytest.fixture
def teachers(session, winter) -> list[Teacher]:
    return session.scalars(select(Teacher).order_by(Teacher.id)).all()


def url(semester: Semester, teacher: Teacher) -> str:
    return f"/api/semesters/{semester.id}/teachers/{teacher.id}/availability"


def copy(client, target: Semester, source: Semester, teacher: Teacher | None = None):
    body = {"from_semester_id": source.id, **({"teacher_id": teacher.id} if teacher else {})}
    return client.post(f"/api/semesters/{target.id}/availability/copy", json=body)


def test_entries_are_copied_and_wait_for_confirmation(client, winter, summer, teachers):
    first, second = teachers[:2]
    client.put(url(winter, first), json=GRID)
    client.put(url(winter, second), json={"no_restrictions": True})

    response = copy(client, summer, winter)

    assert response.status_code == 200
    assert response.json() == {"copied": 2, "skipped": 0}
    copied = client.get(url(summer, first)).json()
    assert copied == {
        "teacher_id": first.id,
        "entered": True,
        "unconfirmed": True,
        "no_restrictions": False,
        **GRID,
    }
    assert client.get(url(summer, second)).json()["no_restrictions"] is True
    assert client.get(url(summer, second)).json()["unconfirmed"] is True


def test_source_semester_is_not_changed(client, winter, summer, teachers):
    client.put(url(winter, teachers[0]), json=GRID)
    before = client.get(url(winter, teachers[0])).json()

    copy(client, summer, winter)

    assert client.get(url(winter, teachers[0])).json() == before
    assert before["unconfirmed"] is False


def test_teachers_already_entered_are_left_alone(client, winter, summer, teachers):
    first, second = teachers[:2]
    client.put(url(winter, first), json=GRID)
    client.put(url(winter, second), json=GRID)
    client.put(url(summer, first), json={"prefer": [[3, 3]]})

    response = copy(client, summer, winter)

    assert response.json() == {"copied": 1, "skipped": 1}
    kept = client.get(url(summer, first)).json()
    assert (kept["prefer"], kept["unavailable"], kept["unconfirmed"]) == ([[3, 3]], [], False)


def test_copying_twice_copies_nothing_new(client, winter, summer, teachers):
    client.put(url(winter, teachers[0]), json=GRID)
    copy(client, summer, winter)

    assert copy(client, summer, winter).json() == {"copied": 0, "skipped": 1}


def test_saving_the_grid_confirms_it(client, winter, summer, teachers):
    client.put(url(winter, teachers[0]), json=GRID)
    copy(client, summer, winter)

    saved = client.put(url(summer, teachers[0]), json=GRID)

    assert saved.json()["unconfirmed"] is False
    assert client.get(url(summer, teachers[0])).json()["unconfirmed"] is False


def test_copying_for_one_teacher_replaces_their_entry_only(client, winter, summer, teachers):
    first, second = teachers[:2]
    client.put(url(winter, first), json=GRID)
    client.put(url(winter, second), json=GRID)
    client.put(url(summer, first), json={"prefer": [[3, 3]]})

    response = copy(client, summer, winter, first)

    assert response.json() == {"copied": 1, "skipped": 0}
    replaced = client.get(url(summer, first)).json()
    assert (replaced["prefer"], replaced["unavailable"], replaced["unconfirmed"]) == ([[1, 6]], [[0, 0], [0, 1]], True)
    assert client.get(url(summer, second)).json()["entered"] is False


def test_teacher_without_an_entry_in_the_source_cannot_be_copied(client, winter, summer, teachers):
    client.put(url(summer, teachers[0]), json={"prefer": [[3, 3]]})

    response = copy(client, summer, winter, teachers[0])

    assert response.status_code == 409
    assert client.get(url(summer, teachers[0])).json()["prefer"] == [[3, 3]]


def test_semesters_with_different_grids_cannot_be_copied(client, session, winter, summer, teachers):
    client.put(url(winter, teachers[0]), json=GRID)
    summer.slots_per_day = 10
    session.flush()

    response = copy(client, summer, winter)

    assert response.status_code == 409
    assert "mrežu termina" in response.json()["detail"]
    assert client.get(url(summer, teachers[0])).json()["entered"] is False


def test_source_must_be_another_existing_semester(client, winter, summer):
    assert copy(client, winter, winter).status_code == 422
    assert client.post(f"/api/semesters/{winter.id}/availability/copy", json={"from_semester_id": 0}).status_code == 422
    assert client.post("/api/semesters/0/availability/copy", json={"from_semester_id": winter.id}).status_code == 404


def test_copying_is_logged(client, session, winter, summer, teachers):
    client.put(url(winter, teachers[0]), json=GRID)

    copy(client, summer, winter)

    log = session.scalars(select(ChangeLog).where(ChangeLog.action == "copy")).one()
    assert (log.entity, log.entity_id) == ("availability", None)
    assert log.details == {"semester_id": summer.id, "from_semester_id": winter.id, "teachers": 1}
