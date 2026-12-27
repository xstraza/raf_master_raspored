"""Jezgro evaluatora nad običnim podacima: osnovna pravila i vremenski prozor, bez baze."""

from app.constraints.evaluator import evaluate_schedule
from app.scheduling.occupancy import Occupancy
from app.scheduling.problem import ClassSpec, ConstraintSpec, Problem, RoomSpec, Spot

LAB, HALL, ONLINE_ROOM = 1, 2, 3
ROOMS = (
    RoomSpec(id=LAB, capacity=2, room_type="računarska učionica", equipment=frozenset({"projektor"})),
    RoomSpec(id=HALL, capacity=5, room_type="amfiteatar"),
    RoomSpec(id=ONLINE_ROOM, capacity=1, room_type="online"),
)


def lesson(id: int, teacher: int = 1, groups: tuple[int, ...] = (), duration: int = 2, **more) -> ClassSpec:
    return ClassSpec(id=id, teacher_id=teacher, group_ids=groups, duration=duration, size=len(groups), **more)


def problem(*classes: ClassSpec, constraints: tuple[ConstraintSpec, ...] = ()) -> Problem:
    return Problem(days=(0, 1, 2, 3, 4), slots_per_day=12, rooms=ROOMS, classes=classes, constraints=constraints)


def found(problem: Problem, schedule: dict[int, Spot]) -> list[tuple]:
    return [(v.class_session_id, v.kind, v.slots) for v in evaluate_schedule(problem, schedule).violations]


def window(id: int, teacher: int, kind: str, cells: list, weight: int = 1) -> ConstraintSpec:
    parameters = {"subject": "teacher", "subject_id": teacher, "kind": kind, "cells": cells}
    return ConstraintSpec(id=id, type="time_window", parameters=parameters, weight=weight, is_hard=kind == "unavailable")


def test_classes_that_share_nothing_break_no_rule():
    classes = problem(lesson(1, teacher=1, groups=(10,)), lesson(2, teacher=2, groups=(11,)))

    result = evaluate_schedule(classes, {1: Spot(0, 0, LAB), 2: Spot(0, 0, HALL)})

    assert (result.violations, result.score, result.hard_violations) == ([], 0, 0)


def test_teacher_with_two_classes_in_one_slot_breaks_the_rule_for_both():
    classes = problem(lesson(1, teacher=1), lesson(2, teacher=1))

    assert found(classes, {1: Spot(0, 0, LAB), 2: Spot(0, 0, HALL)}) == [
        (1, "teacher_overlap", 2),
        (2, "teacher_overlap", 2),
    ]


def test_overlap_is_checked_in_every_slot_of_the_class_not_only_the_first():
    # Prvi čas traje od slota 0 do 3, a drugi počinje u slotu 2: dele slotove 2 i 3.
    classes = problem(lesson(1, teacher=1, duration=4), lesson(2, teacher=1, duration=3))

    assert found(classes, {1: Spot(0, 0, LAB), 2: Spot(0, 2, HALL)}) == [
        (1, "teacher_overlap", 2),
        (2, "teacher_overlap", 2),
    ]


def test_classes_one_after_another_do_not_overlap():
    classes = problem(lesson(1, teacher=1, groups=(10,)), lesson(2, teacher=1, groups=(10,)))

    assert found(classes, {1: Spot(0, 0, LAB), 2: Spot(0, 2, LAB)}) == []


def test_same_slot_on_another_day_is_not_an_overlap():
    classes = problem(lesson(1, teacher=1, groups=(10,)), lesson(2, teacher=1, groups=(10,)))

    assert found(classes, {1: Spot(0, 0, LAB), 2: Spot(1, 0, LAB)}) == []


def test_group_with_two_classes_in_one_slot_breaks_the_rule_once_per_slot():
    # Drugi čas deli obe grupe sa prvim, ali se slot broji jednom.
    classes = problem(lesson(1, teacher=1, groups=(10, 11)), lesson(2, teacher=2, groups=(10, 11, 12)))

    assert found(classes, {1: Spot(0, 0, HALL), 2: Spot(0, 1, HALL)}) == [
        (1, "group_overlap", 1),
        (1, "room_overlap", 1),
        (2, "group_overlap", 1),
        (2, "room_overlap", 1),
    ]


def test_two_classes_in_one_room_break_the_room_rule():
    classes = problem(lesson(1, teacher=1), lesson(2, teacher=2))

    assert found(classes, {1: Spot(2, 5, LAB), 2: Spot(2, 6, LAB)}) == [(1, "room_overlap", 1), (2, "room_overlap", 1)]


def test_online_room_holds_several_classes_at_once_and_has_no_capacity():
    classes = problem(
        lesson(1, teacher=1, groups=(10, 11), required_room_type="online"),
        lesson(2, teacher=2, groups=(12,), required_room_type="online"),
    )

    assert found(classes, {1: Spot(0, 0, ONLINE_ROOM), 2: Spot(0, 0, ONLINE_ROOM)}) == []


def test_online_class_still_takes_its_teacher_and_groups():
    classes = problem(lesson(1, teacher=1, groups=(10,)), lesson(2, teacher=1, groups=(10,)))

    assert found(classes, {1: Spot(0, 0, ONLINE_ROOM), 2: Spot(0, 0, LAB)}) == [
        (1, "teacher_overlap", 2),
        (1, "group_overlap", 2),
        (2, "teacher_overlap", 2),
        (2, "group_overlap", 2),
    ]


def test_room_smaller_than_the_groups_of_the_class_breaks_capacity():
    classes = problem(lesson(1, groups=(10, 11, 12)))

    assert found(classes, {1: Spot(0, 0, LAB)}) == [(1, "capacity", 2)]
    assert found(classes, {1: Spot(0, 0, HALL)}) == []


def test_capacity_is_not_checked_when_a_size_or_the_capacity_is_unknown():
    unknown_size = ClassSpec(id=1, teacher_id=1, group_ids=(10, 11, 12), duration=2, size=None)
    unknown_capacity = Problem(
        days=(0,), slots_per_day=12, rooms=(RoomSpec(id=LAB),), classes=(lesson(1, groups=(10, 11, 12)),)
    )

    assert found(problem(unknown_size), {1: Spot(0, 0, LAB)}) == []
    assert found(unknown_capacity, {1: Spot(0, 0, LAB)}) == []


def test_room_of_another_type_breaks_the_room_type_rule():
    classes = problem(lesson(1, required_room_type="amfiteatar"))

    assert found(classes, {1: Spot(0, 0, LAB)}) == [(1, "room_type", 2)]
    assert found(classes, {1: Spot(0, 0, HALL)}) == []


def test_class_without_a_required_type_fits_any_room():
    assert found(problem(lesson(1)), {1: Spot(0, 0, HALL)}) == []


def test_room_without_required_equipment_breaks_the_equipment_rule():
    classes = problem(lesson(1, required_equipment=frozenset({"projektor"})))

    assert found(classes, {1: Spot(0, 0, HALL)}) == [(1, "equipment", 2)]
    assert found(classes, {1: Spot(0, 0, LAB)}) == []


def test_class_outside_the_grid_is_a_violation():
    classes = problem(lesson(1, duration=3))

    # Dva slota su u mreži, treći je posle poslednjeg slota u danu.
    assert found(classes, {1: Spot(0, 10, LAB)}) == [(1, "outside_grid", 1)]
    # Subota nije radni dan semestra.
    assert found(classes, {1: Spot(5, 0, LAB)}) == [(1, "outside_grid", 3)]


def test_basic_violations_are_hard_carry_a_reason_and_no_constraint():
    classes = problem(lesson(1, teacher=1), lesson(2, teacher=1))

    violation = evaluate_schedule(classes, {1: Spot(0, 0, LAB), 2: Spot(0, 0, HALL)}, {1: 71, 2: 72}).violations[0]

    assert (violation.is_hard, violation.penalty, violation.priority, violation.constraint_id) == (True, 0, None, None)
    assert (violation.placement_id, violation.teacher_id) == (71, 1)
    assert violation.reason == "Nastavnik ima drugi čas u istom terminu."


def test_unscheduled_class_breaks_nothing():
    classes = problem(lesson(1, teacher=1), lesson(2, teacher=1))

    assert found(classes, {1: Spot(0, 0, LAB)}) == []


def test_time_window_is_scored_slot_by_slot():
    constraints = (
        window(1, 1, "unavailable", [[0, 0]]),
        window(2, 1, "avoid", [[0, 1]], weight=5),
        window(3, 1, "prefer", [[2, 5]], weight=2),
    )
    classes = problem(lesson(1, teacher=1, duration=3), constraints=constraints)

    result = evaluate_schedule(classes, {1: Spot(0, 0, LAB)})

    assert [(v.constraint_id, v.kind, v.is_hard, v.priority, v.slots, v.penalty) for v in result.violations] == [
        (1, "unavailable", True, None, 1, 0),
        (2, "avoid", False, 5, 1, 5),
        (3, "prefer", False, 2, 1, 2),
    ]
    assert (result.score, result.hard_violations) == (7, 1)
    assert [v.reason for v in result.violations] == [
        "Nastavnik u ovom terminu ne može.",
        "Nastavnik u ovom terminu radije ne bi.",
        "Termin je van željenih termina nastavnika.",
    ]


def test_time_window_of_another_teacher_does_not_count():
    classes = problem(lesson(1, teacher=1), constraints=(window(1, 2, "unavailable", [[0, 0], [0, 1]]),))

    assert found(classes, {1: Spot(0, 0, LAB)}) == []


def test_occupancy_returns_to_empty_when_a_class_is_removed():
    cls = lesson(1, teacher=1, groups=(10, 11), duration=3)
    classes = problem(cls)
    occupancy = Occupancy(classes)

    occupancy.add(cls, Spot(1, 4, LAB))
    assert occupancy.teachers[1][12 + 4 : 12 + 7] == [1, 1, 1]
    assert sum(occupancy.groups[10]) == sum(occupancy.groups[11]) == sum(occupancy.rooms[LAB]) == 3
    assert occupancy.overlaps(cls, Spot(1, 4, LAB)) == (0, 0, 0)

    occupancy.remove(cls, Spot(1, 4, LAB))
    assert not any(occupancy.teachers[1]) and not any(occupancy.groups[10]) and not any(occupancy.rooms[LAB])
