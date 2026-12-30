"""Ocena verzije rasporeda: vremenski prozori nastavnika i osnovna pravila. Raspored je iz primera u test_schedule_import."""

import pytest
from sqlalchemy import select

from app.constraints import general
from app.constraints.catalog import penalty_per_slot
from app.models import ClassSession, Constraint, Placement, Room, ScheduleVersion, Semester, Teacher
from tests.test_schedule_weeks import winter  # noqa: F401

# Petrović drži predavanja ponedeljkom u slotovima 0, 1 i 2.
# Milić drži vežbe utorkom u slotovima 0 i 1, pa 2 i 3, i demonstracije sredom u slotu 8.
MONDAY = [[0, 0], [0, 1], [0, 2]]


@pytest.fixture(autouse=True)
def only_windows_and_basic_rules(session, winter) -> None:
    """Pravila za ceo raspored su isključena, da se ovde vide samo prozori i osnovna pravila."""
    for kind in general.TYPES:
        session.add(Constraint(semester=winter, type=kind.name, parameters={"enabled": False}, weight=kind.default_weight))
    session.flush()


@pytest.fixture
def version(session, winter) -> ScheduleVersion:
    return session.scalars(select(ScheduleVersion).where(ScheduleVersion.semester_id == winter.id)).one()


def teacher(session, last_name: str) -> Teacher:
    return session.scalars(select(Teacher).where(Teacher.last_name == last_name)).one()


def enter(client, semester: Semester, who: Teacher, **grid) -> None:
    response = client.put(f"/api/semesters/{semester.id}/teachers/{who.id}/availability", json=grid)
    assert response.status_code == 200


def evaluation(client, version: ScheduleVersion) -> dict:
    response = client.get(f"/api/schedule-versions/{version.id}/evaluation")
    assert response.status_code == 200
    return response.json()


def found(client, version: ScheduleVersion) -> list[tuple]:
    return [(v["kind"], v["is_hard"], v["priority"], v["slots"], v["penalty"]) for v in evaluation(client, version)["violations"]]


def test_schedule_without_constraints_has_no_violations(client, version):
    assert evaluation(client, version) == {
        "score": 0,
        "hard_violations": 0,
        "rules": [],
        "violations": [],
        "teachers": [],
    }


def test_class_in_an_unavailable_cell_is_a_hard_violation_without_penalty(client, session, winter, version):
    petrovic = teacher(session, "Petrović")
    enter(client, winter, petrovic, unavailable=MONDAY)

    result = evaluation(client, version)

    assert (result["score"], result["hard_violations"]) == (0, 1)
    assert found(client, version) == [("unavailable", True, None, 3, 0)]
    violation = result["violations"][0]
    placement = session.get(Placement, violation["placement_id"])
    assert (placement.day, placement.start_slot) == (0, 0)
    assert violation["class_session_id"] == placement.class_session_id
    assert violation["teacher_id"] == petrovic.id
    assert result["teachers"] == [{"teacher_id": petrovic.id, "score": 0, "hard_violations": 1}]


def test_class_in_an_avoid_cell_costs_the_priority_per_slot(client, session, winter, version):
    enter(client, winter, teacher(session, "Petrović"), avoid=MONDAY, avoid_priority=4)

    assert found(client, version) == [("avoid", False, 4, 3, 12)]
    assert evaluation(client, version)["score"] == 12


def test_class_in_a_preferred_cell_costs_nothing(client, session, winter, version):
    enter(client, winter, teacher(session, "Petrović"), prefer=MONDAY)

    assert found(client, version) == []


def test_class_in_a_free_cell_costs_nothing_without_preferred_cells(client, session, winter, version):
    enter(client, winter, teacher(session, "Petrović"), avoid=[[4, 0]], unavailable=[[3, 0]])

    assert found(client, version) == []


def test_class_in_a_free_cell_costs_the_prefer_priority_when_the_teacher_has_preferred_cells(
    client, session, winter, version
):
    enter(client, winter, teacher(session, "Petrović"), prefer=[[2, 5]], prefer_priority=2)

    assert found(client, version) == [("prefer", False, 2, 3, 6)]


def test_class_across_several_states_is_scored_cell_by_cell(client, session, winter, version):
    # Slot 0 ne može, slot 1 radije ne, slot 2 je slobodan, a nastavnik ima željene ćelije.
    enter(
        client,
        winter,
        teacher(session, "Petrović"),
        unavailable=[[0, 0]],
        avoid=[[0, 1]],
        prefer=[[2, 5]],
        avoid_priority=5,
        prefer_priority=1,
    )

    assert found(client, version) == [("unavailable", True, None, 1, 0), ("avoid", False, 5, 1, 5), ("prefer", False, 1, 1, 1)]
    assert evaluation(client, version)["score"] == 6


def test_only_the_slots_inside_the_window_count(client, session, winter, version):
    enter(client, winter, teacher(session, "Petrović"), avoid=[[0, 2], [0, 3], [0, 4]], avoid_priority=3)

    assert found(client, version) == [("avoid", False, 3, 1, 3)]


def test_scores_are_summed_per_teacher(client, session, winter, version):
    petrovic, milic = teacher(session, "Petrović"), teacher(session, "Milić")
    enter(client, winter, petrovic, avoid=MONDAY, avoid_priority=1)
    # Obe vežbe utorkom i demonstracije sredom: pet slotova van željenog termina.
    enter(client, winter, milic, prefer=[[4, 0]], prefer_priority=2, unavailable=[[2, 8]])

    result = evaluation(client, version)

    assert result["score"] == 3 + 8
    assert result["hard_violations"] == 1
    assert result["teachers"] == sorted(
        [
            {"teacher_id": petrovic.id, "score": 3, "hard_violations": 0},
            {"teacher_id": milic.id, "score": 8, "hard_violations": 1},
        ],
        key=lambda own: own["teacher_id"],
    )


def test_class_taken_over_by_another_teacher_follows_that_teacher(client, session, winter, version):
    petrovic, milic = teacher(session, "Petrović"), teacher(session, "Milić")
    enter(client, winter, petrovic, unavailable=MONDAY)
    enter(client, winter, milic, avoid=MONDAY, avoid_priority=2)
    lecture = session.scalars(select(ClassSession).where(ClassSession.teacher_id == petrovic.id)).one()

    lecture.teacher_id = milic.id
    session.flush()

    result = evaluation(client, version)
    assert found(client, version) == [("avoid", False, 2, 3, 6)]
    assert result["violations"][0]["teacher_id"] == milic.id


def test_moving_the_class_out_of_the_window_clears_the_violation(client, session, winter, version):
    enter(client, winter, teacher(session, "Petrović"), unavailable=MONDAY)
    placement = session.get(Placement, evaluation(client, version)["violations"][0]["placement_id"])

    moved = client.patch(
        f"/api/placements/{placement.id}", json={"day": 3, "start_slot": 8, "room_id": placement.room_id}
    )

    assert moved.status_code == 200
    assert evaluation(client, version)["hard_violations"] == 0


def test_imported_schedule_breaks_no_basic_rule(client, version):
    assert evaluation(client, version)["hard_violations"] == 0


def test_two_classes_moved_into_one_room_and_slot_break_the_basic_rules(client, session, version):
    # Vežbe utorkom od slota 0 i od slota 2 su u istoj učionici i drži ih isti nastavnik.
    first, second = session.scalars(
        select(Placement).where(Placement.schedule_version_id == version.id, Placement.day == 1).order_by(Placement.start_slot)
    ).all()
    second.start_slot = first.start_slot + 1
    session.flush()

    result = evaluation(client, version)

    kinds = [(v["class_session_id"], v["kind"], v["slots"], v["is_hard"]) for v in result["violations"]]
    assert kinds == [
        (first.class_session_id, "teacher_overlap", 1, True),
        (first.class_session_id, "room_overlap", 1, True),
        (second.class_session_id, "teacher_overlap", 1, True),
        (second.class_session_id, "room_overlap", 1, True),
    ]
    assert (result["score"], result["hard_violations"]) == (0, 4)
    violation = result["violations"][0]
    assert (violation["constraint_id"], violation["placement_id"]) == (None, first.id)
    assert violation["reason"] == "Nastavnik ima drugi čas u istom terminu."


def test_score_is_broken_down_by_rule_with_hard_rules_first(client, session, winter, version):
    # Dva časa utorkom se preklapaju, a ponedeljak je Petroviću „radije ne”.
    first, second = session.scalars(
        select(Placement).where(Placement.schedule_version_id == version.id, Placement.day == 1).order_by(Placement.start_slot)
    ).all()
    second.start_slot = first.start_slot + 1
    session.flush()
    enter(client, winter, teacher(session, "Petrović"), avoid=MONDAY, avoid_priority=2)

    result = evaluation(client, version)

    penalty = 3 * penalty_per_slot(2)
    assert result["rules"] == [
        {"kind": "room_overlap", "is_hard": True, "violations": 2, "units": 2, "penalty": 0},
        {"kind": "teacher_overlap", "is_hard": True, "violations": 2, "units": 2, "penalty": 0},
        {"kind": "avoid", "is_hard": False, "violations": 1, "units": 3, "penalty": penalty},
    ]
    assert result["score"] == sum(rule["penalty"] for rule in result["rules"]) == penalty
    assert result["hard_violations"] == sum(rule["violations"] for rule in result["rules"] if rule["is_hard"]) == 4


def test_class_moved_to_a_room_of_another_type_breaks_the_room_type_rule(client, session, version):
    lecture = session.scalars(select(Placement).where(Placement.schedule_version_id == version.id, Placement.day == 0)).one()
    lab = session.scalars(select(Room).where(Room.name == "Raf 12")).one()
    lecture.room_id = lab.id
    session.flush()

    kinds = [(v["kind"], v["slots"]) for v in evaluation(client, version)["violations"]]

    assert kinds == [("room_type", 3)]


def test_violation_of_a_time_window_carries_its_constraint_and_reason(client, session, winter, version):
    enter(client, winter, teacher(session, "Petrović"), unavailable=MONDAY)

    violation = evaluation(client, version)["violations"][0]

    assert violation["constraint_id"] is not None
    assert violation["reason"] == "Nastavnik u ovom terminu ne može."


def test_penalty_grows_with_priority():
    assert [penalty_per_slot(priority) for priority in range(1, 6)] == [1, 2, 3, 4, 5]


def test_unknown_version_is_not_found(client):
    assert client.get("/api/schedule-versions/0/evaluation").status_code == 404
