"""Dostupnost nastavnika: mreža vremenskih prozora i katalog tipova ograničenja."""

import pytest
from sqlalchemy import select

from app.constraints import InvalidConstraint, new_constraint
from app.models import ChangeLog, Constraint, Semester, Teacher, Term
from tests.test_schedule_weeks import winter  # noqa: F401

# Ponedeljak i sreda pre 15h ne može, petak ujutru radije ne, utorak popodne želi.
GRID = {
    "unavailable": [[0, 0], [0, 1], [2, 0]],
    "avoid": [[4, 0], [4, 1]],
    "prefer": [[1, 6], [1, 7]],
    "avoid_priority": 2,
    "prefer_priority": 5,
    "note": "Mogu ponedeljkom i sredom posle 15h.",
    "no_restrictions": False,
}
EMPTY = {
    "entered": False,
    "unavailable": [],
    "avoid": [],
    "prefer": [],
    "avoid_priority": 3,
    "prefer_priority": 3,
    "note": "",
    "no_restrictions": False,
    "unconfirmed": False,
}


@pytest.fixture
def teacher(session, winter) -> Teacher:
    return session.scalars(select(Teacher).order_by(Teacher.id)).first()


def url(semester: Semester, teacher: Teacher) -> str:
    return f"/api/semesters/{semester.id}/teachers/{teacher.id}/availability"


def stored(session, semester: Semester) -> list[tuple]:
    rows = session.scalars(select(Constraint).where(Constraint.semester_id == semester.id).order_by(Constraint.id))
    return [(row.parameters["kind"], row.parameters["cells"], row.weight, row.is_hard) for row in rows]


def test_teacher_without_entry_has_an_empty_grid(client, winter, teacher):
    response = client.get(url(winter, teacher))

    assert response.status_code == 200
    assert response.json() == {"teacher_id": teacher.id, **EMPTY}


def test_grid_is_saved_and_read_back(client, winter, teacher):
    response = client.put(url(winter, teacher), json=GRID)

    assert response.status_code == 200
    assert response.json() == {"teacher_id": teacher.id, "entered": True, "unconfirmed": False, **GRID}
    assert client.get(url(winter, teacher)).json() == response.json()


def test_grid_is_stored_as_one_constraint_per_state(client, session, winter, teacher):
    client.put(url(winter, teacher), json=GRID)

    assert stored(session, winter) == [
        ("unavailable", [[0, 0], [0, 1], [2, 0]], 1, True),
        ("avoid", [[4, 0], [4, 1]], 2, False),
        ("prefer", [[1, 6], [1, 7]], 5, False),
    ]


def test_cells_are_stored_in_order(client, session, winter, teacher):
    client.put(url(winter, teacher), json={"avoid": [[4, 1], [0, 3], [4, 0]]})

    assert stored(session, winter)[1][1] == [[0, 3], [4, 0], [4, 1]]


def test_saving_replaces_the_previous_grid(client, session, winter, teacher):
    client.put(url(winter, teacher), json=GRID)
    client.put(url(winter, teacher), json={"prefer": [[3, 2]], "prefer_priority": 1})

    assert stored(session, winter) == [("unavailable", [], 1, True), ("prefer", [[3, 2]], 1, False)]


def test_empty_grid_removes_the_entry(client, session, winter, teacher):
    client.put(url(winter, teacher), json=GRID)

    response = client.put(url(winter, teacher), json={})

    assert response.json() == {"teacher_id": teacher.id, **EMPTY}
    assert stored(session, winter) == []


def test_no_restrictions_is_an_entry_without_cells(client, session, winter, teacher):
    response = client.put(url(winter, teacher), json={"no_restrictions": True})

    assert response.json() == {"teacher_id": teacher.id, **EMPTY, "entered": True, "no_restrictions": True}
    assert stored(session, winter) == [("unavailable", [], 1, True)]


def test_note_alone_is_kept(client, winter, teacher):
    client.put(url(winter, teacher), json={"note": "  Javiće se do petka. "})

    assert client.get(url(winter, teacher)).json() == {
        "teacher_id": teacher.id,
        **EMPTY,
        "entered": True,
        "note": "Javiće se do petka.",
    }


@pytest.mark.parametrize(
    "grid",
    [
        {"unavailable": [[5, 0]]},  # subota nije radni dan
        {"avoid": [[0, 12]]},  # dan ima 12 slotova
        {"prefer": [[0, -1]]},
        {"unavailable": [[0, 0]], "prefer": [[0, 0]]},  # jedna ćelija, dva stanja
        {"avoid": [[0, 0], [0, 0]]},
        {"avoid": [[0, 0, 0]]},
        {"avoid": [[0, 0]], "avoid_priority": 0},
        {"prefer": [[0, 0]], "prefer_priority": 6},
        {"no_restrictions": True, "avoid": [[0, 0]]},
        {"note": "x" * 2001},
    ],
)
def test_invalid_grid_is_refused_and_nothing_changes(client, session, winter, teacher, grid):
    client.put(url(winter, teacher), json=GRID)

    assert client.put(url(winter, teacher), json=grid).status_code == 422
    assert client.get(url(winter, teacher)).json() == {"teacher_id": teacher.id, "entered": True, "unconfirmed": False, **GRID}


def test_unknown_semester_or_teacher_is_not_found(client, winter, teacher):
    assert client.get(f"/api/semesters/0/teachers/{teacher.id}/availability").status_code == 404
    assert client.get(f"/api/semesters/{winter.id}/teachers/0/availability").status_code == 404
    assert client.put(f"/api/semesters/0/teachers/{teacher.id}/availability", json=GRID).status_code == 404
    assert client.put(f"/api/semesters/{winter.id}/teachers/0/availability", json=GRID).status_code == 404


def test_grid_belongs_to_one_teacher_and_one_semester(client, session, winter, teacher):
    other = session.scalars(select(Teacher).order_by(Teacher.id)).all()[1]
    summer = session.scalars(select(Semester).where(Semester.term == Term.SUMMER)).one()
    client.put(url(winter, other), json={"prefer": [[2, 2]]})
    client.put(url(summer, teacher), json={"avoid": [[3, 3]]})

    client.put(url(winter, teacher), json=GRID)
    client.put(url(winter, teacher), json={})

    assert client.get(url(winter, other)).json()["prefer"] == [[2, 2]]
    assert client.get(url(summer, teacher)).json()["avoid"] == [[3, 3]]


def test_saving_is_logged_with_cell_counts(client, session, winter, teacher):
    client.put(url(winter, teacher), json=GRID)

    log = session.scalars(select(ChangeLog).where(ChangeLog.entity == "availability")).one()
    assert (log.entity_id, log.action) == (teacher.id, "update")
    assert log.details == {
        "semester_id": winter.id,
        "from": {"unavailable": 0, "avoid": 0, "prefer": 0, "no_restrictions": False},
        "to": {"unavailable": 3, "avoid": 2, "prefer": 2, "no_restrictions": False},
    }


def test_constraints_of_a_semester_are_listed(client, winter, teacher):
    client.put(url(winter, teacher), json=GRID)

    response = client.get(f"/api/semesters/{winter.id}/constraints")

    assert response.status_code == 200
    assert [(c["type"], c["parameters"]["kind"], c["weight"], c["is_hard"]) for c in response.json()] == [
        ("time_window", "unavailable", 1, True),
        ("time_window", "avoid", 2, False),
        ("time_window", "prefer", 5, False),
    ]
    assert response.json()[0]["parameters"] == {
        "subject": "teacher",
        "subject_id": teacher.id,
        "kind": "unavailable",
        "cells": [[0, 0], [0, 1], [2, 0]],
        "note": GRID["note"],
        "no_restrictions": False,
        "unconfirmed": False,
    }
    assert client.get("/api/semesters/0/constraints").status_code == 404


def test_deleting_a_teacher_deletes_their_constraints(client, session, winter, teacher):
    created = client.post("/api/teachers", json={"first_name": "Nikola", "last_name": "Nikolic", "title": "teacher"})
    new = session.get(Teacher, created.json()["id"])
    client.put(url(winter, new), json=GRID)
    client.put(url(winter, teacher), json={"prefer": [[2, 2]]})

    assert client.delete(f"/api/teachers/{new.id}").status_code == 204

    assert stored(session, winter) == [("unavailable", [], 1, True), ("prefer", [[2, 2]], 3, False)]


def window(teacher: Teacher, **changes) -> dict:
    return {"subject": "teacher", "subject_id": teacher.id, "kind": "avoid", "cells": [[0, 0]], **changes}


def test_unknown_constraint_type_is_refused(session, winter, teacher):
    with pytest.raises(InvalidConstraint, match="ne postoji"):
        new_constraint(session, winter, "nepoznat", window(teacher))


@pytest.mark.parametrize(
    ("changes", "weight", "is_hard"),
    [
        ({}, 3, True),  # „radije ne” nije tvrdo
        ({"kind": "unavailable"}, 3, False),  # „ne može” nije meko
        ({}, 6, False),
        ({"subject": "room"}, 3, False),
        ({"subject_id": 0}, 3, False),
        ({"kind": "sometimes"}, 3, False),
        ({"cells": [[0, 99]]}, 3, False),
        ({"extra": 1}, 3, False),
    ],
)
def test_time_window_parameters_are_checked(session, winter, teacher, changes, weight, is_hard):
    with pytest.raises(InvalidConstraint):
        new_constraint(session, winter, "time_window", window(teacher, **changes), weight, is_hard)


def test_valid_time_window_is_accepted(session, winter, teacher):
    constraint = new_constraint(session, winter, "time_window", window(teacher, cells=[[1, 1], [0, 0]]), 4)

    assert constraint.parameters["cells"] == [[0, 0], [1, 1]]
    assert (constraint.type, constraint.weight, constraint.is_hard) == ("time_window", 4, False)
