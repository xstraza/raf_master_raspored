"""Pravila za ceo raspored: pauze, nastavni dani, dnevna granica i predavanje pre vežbi."""

import pytest
from sqlalchemy import select

from app.constraints import TYPES, general, with_defaults
from app.constraints.evaluator import evaluate_schedule
from app.constraints.general import gap_slots
from app.models import ChangeLog, Constraint, ScheduleVersion
from app.scheduling.problem import ClassSpec, ConstraintSpec, Problem, RoomSpec, Spot
from tests.test_schedule_weeks import winter  # noqa: F401

ROOMS = tuple(RoomSpec(id=id) for id in (1, 2, 3))


def lesson(id: int, teacher: int, groups: tuple[int, ...] = (), duration: int = 2, **more) -> ClassSpec:
    return ClassSpec(id=id, teacher_id=teacher, group_ids=groups, duration=duration, **more)


def rule(type: str, weight: int | None = None, **parameters) -> ConstraintSpec:
    kind = TYPES[type]
    return ConstraintSpec(
        id=None,
        type=type,
        parameters={**kind.default_parameters, **parameters},
        weight=kind.default_weight if weight is None else weight,
    )


def found(classes: tuple[ClassSpec, ...], schedule: dict[int, Spot], *rules: ConstraintSpec) -> list[tuple]:
    problem = Problem(days=(0, 1, 2, 3, 4), slots_per_day=12, rooms=ROOMS, classes=classes, constraints=rules)
    violations = evaluate_schedule(problem, schedule).violations
    return [(v.kind, v.teacher_id, v.group_id, v.day, v.slots, v.penalty) for v in violations]


def bits(*slots: int) -> int:
    return sum(1 << slot for slot in slots)


@pytest.mark.parametrize(
    ("occupied", "gaps"),
    [
        (0, 0),
        (bits(3), 0),
        (bits(0, 1, 2), 0),
        (bits(0, 2), 1),
        (bits(0, 1, 4, 5), 2),
        (bits(2, 5, 11), 7),
        (bits(0, 11), 10),
    ],
)
def test_gaps_are_the_free_slots_between_the_first_and_last_class_of_the_day(occupied, gaps):
    assert gap_slots(occupied) == gaps


def test_teacher_gap_costs_its_weight_per_free_slot_between_classes():
    classes = (lesson(1, teacher=1), lesson(2, teacher=1))

    # Časovi u slotovima 0, 1 i 5, 6: tri slobodna slota između.
    assert found(classes, {1: Spot(0, 0, 1), 2: Spot(0, 5, 1)}, rule("teacher_gaps")) == [
        ("teacher_gap", 1, None, 0, 3, 12)
    ]


def test_group_gap_is_counted_for_each_group_of_the_class():
    classes = (lesson(1, teacher=1, groups=(10, 11)), lesson(2, teacher=2, groups=(10,)))

    assert found(classes, {1: Spot(2, 0, 1), 2: Spot(2, 3, 1)}, rule("group_gaps")) == [("group_gap", None, 10, 2, 1, 3)]


def test_classes_on_different_days_make_no_gap():
    classes = (lesson(1, teacher=1, groups=(10,)), lesson(2, teacher=1, groups=(10,)))

    assert found(classes, {1: Spot(0, 0, 1), 2: Spot(1, 8, 1)}, rule("teacher_gaps"), rule("group_gaps")) == []


def test_gap_rule_of_teachers_does_not_score_groups():
    classes = (lesson(1, teacher=1, groups=(10,)), lesson(2, teacher=2, groups=(10,)))

    assert found(classes, {1: Spot(0, 0, 1), 2: Spot(0, 4, 1)}, rule("teacher_gaps")) == []


def test_each_day_with_a_class_costs_the_teacher_and_each_group():
    classes = (lesson(1, teacher=1, groups=(10,)), lesson(2, teacher=1, groups=(10, 11)))

    assert found(classes, {1: Spot(0, 0, 1), 2: Spot(3, 0, 1)}, rule("teaching_day")) == [
        ("teaching_day", 1, None, 0, 1, 6),
        ("teaching_day", 1, None, 3, 1, 6),
        ("teaching_day", None, 10, 0, 1, 6),
        ("teaching_day", None, 10, 3, 1, 6),
        ("teaching_day", None, 11, 3, 1, 6),
    ]


def test_two_classes_on_one_day_are_one_teaching_day():
    classes = (lesson(1, teacher=1), lesson(2, teacher=1))

    assert found(classes, {1: Spot(0, 0, 1), 2: Spot(0, 2, 1)}, rule("teaching_day")) == [
        ("teaching_day", 1, None, 0, 1, 6)
    ]


def test_slots_over_the_daily_limit_cost_teachers_above_six_and_groups_above_eight():
    # Nastavnik i grupa imaju devet slotova u danu.
    classes = tuple(lesson(id, teacher=1, groups=(10,), duration=3) for id in (1, 2, 3))
    schedule = {1: Spot(0, 0, 1), 2: Spot(0, 3, 1), 3: Spot(0, 6, 1)}

    assert found(classes, schedule, rule("daily_limit")) == [
        ("daily_limit", 1, None, 0, 3, 6),
        ("daily_limit", None, 10, 0, 1, 2),
    ]


def test_daily_limits_are_parameters_of_the_rule():
    classes = tuple(lesson(id, teacher=1, groups=(10,), duration=3) for id in (1, 2))
    schedule = {1: Spot(0, 0, 1), 2: Spot(0, 3, 1)}

    assert found(classes, schedule, rule("daily_limit")) == []
    assert found(classes, schedule, rule("daily_limit", group_limit=4, teacher_limit=5, weight=10)) == [
        ("daily_limit", 1, None, 0, 1, 10),
        ("daily_limit", None, 10, 0, 2, 20),
    ]


def course_classes() -> tuple[ClassSpec, ...]:
    return (
        lesson(1, teacher=1, groups=(10, 11), course_id=7, class_type="lecture"),
        lesson(2, teacher=2, groups=(10,), course_id=7, class_type="exercise"),
        lesson(3, teacher=2, groups=(11,), course_id=7, class_type="exercise"),
    )


def test_exercises_before_the_lecture_cost_each_group_and_course_pair():
    # Predavanje je u sredu. Grupa 10 ima vežbe u ponedeljak, a grupa 11 u petak.
    schedule = {1: Spot(2, 0, 1), 2: Spot(0, 0, 1), 3: Spot(4, 0, 1)}

    violations = evaluate_schedule(
        Problem(days=(0, 1, 2, 3, 4), slots_per_day=12, rooms=ROOMS, classes=course_classes(), constraints=(rule("lecture_first"),)),
        schedule,
    ).violations

    assert [(v.kind, v.group_id, v.course_id, v.penalty) for v in violations] == [("exercise_before_lecture", 10, 7, 1)]


def test_exercises_earlier_on_the_day_of_the_lecture_also_count():
    schedule = {1: Spot(2, 4, 1), 2: Spot(2, 0, 2), 3: Spot(2, 6, 3)}

    assert [v[0] for v in found(course_classes(), schedule, rule("lecture_first"))] == ["exercise_before_lecture"]


def test_course_without_a_lecture_or_without_exercises_breaks_nothing():
    only_exercises = course_classes()[1:]

    assert found(only_exercises, {2: Spot(0, 0, 1), 3: Spot(1, 0, 1)}, rule("lecture_first")) == []
    assert found(course_classes(), {1: Spot(4, 0, 1)}, rule("lecture_first")) == []


def test_disabled_rule_costs_nothing():
    classes = (lesson(1, teacher=1), lesson(2, teacher=1))
    schedule = {1: Spot(0, 0, 1), 2: Spot(0, 5, 1)}

    assert found(classes, schedule, rule("teacher_gaps", enabled=False), rule("teaching_day", enabled=False)) == []


def test_rules_are_soft_and_carry_a_reason():
    classes = (lesson(1, teacher=1), lesson(2, teacher=1))
    problem = Problem(days=(0,), slots_per_day=12, rooms=ROOMS, classes=classes, constraints=(rule("teacher_gaps"),))

    result = evaluate_schedule(problem, {1: Spot(0, 0, 1), 2: Spot(0, 5, 1)})

    violation = result.violations[0]
    assert (violation.is_hard, violation.priority, violation.class_session_id) == (False, 4, None)
    assert violation.reason == "Nastavnik ima pauzu između časova."
    assert (result.score, result.hard_violations) == (12, 0)


def test_rule_without_an_instance_applies_in_its_default_form():
    window = ConstraintSpec(id=1, type="time_window", parameters={})
    entered = ConstraintSpec(id=2, type="teacher_gaps", parameters={"enabled": False}, weight=9)

    constraints = with_defaults([window, entered])

    assert constraints[:2] == (window, entered)
    assert [(c.type, c.weight, c.id) for c in constraints[2:]] == [
        ("group_gaps", 3, None),
        ("teaching_day", 6, None),
        ("daily_limit", 2, None),
        ("lecture_first", 1, None),
        ("time_of_day", 0, None),
    ]
    assert constraints[4].parameters == {"enabled": True, "group_limit": 8, "teacher_limit": 6}


# Preko API-ja, nad rasporedom iz primera u test_schedule_import: pet dana nastavnika i devet dana grupa.


@pytest.fixture
def version(session, winter) -> ScheduleVersion:
    return session.scalars(select(ScheduleVersion).where(ScheduleVersion.semester_id == winter.id)).one()


def score(client, version: ScheduleVersion) -> int:
    return client.get(f"/api/schedule-versions/{version.id}/evaluation").json()["score"]


def test_semester_has_every_rule_in_its_default_form(client, winter):
    rules = client.get(f"/api/semesters/{winter.id}/rules").json()

    assert [(r["type"], r["label"], r["enabled"], r["weight"], r["default_weight"]) for r in rules] == [
        ("teacher_gaps", "Pauze nastavnika", True, 4, 4),
        ("group_gaps", "Pauze grupe", True, 3, 3),
        ("teaching_day", "Nastavni dan", True, 6, 6),
        ("daily_limit", "Dnevna granica", True, 2, 2),
        ("lecture_first", "Predavanje pre vežbi", True, 1, 1),
        ("time_of_day", "Doba dana", True, 0, 0),
    ]
    assert [r["parameters"] for r in rules] == [
        {},
        {},
        {},
        {"group_limit": 8, "teacher_limit": 6},
        {},
        {"early_until": 0, "late_from": 9},
    ]


def test_default_rules_are_part_of_the_score(client, version):
    result = client.get(f"/api/schedule-versions/{version.id}/evaluation").json()

    # Kasni termini se broje, ali sa težinom 0 ne ulaze u ocenu.
    assert {v["kind"] for v in result["violations"]} == {"teaching_day", "late_slot"}
    assert {v["penalty"] for v in result["violations"] if v["kind"] == "late_slot"} == {0}
    assert (result["score"], result["hard_violations"]) == ((5 + 9) * 6, 0)
    assert sum(own["score"] for own in result["teachers"]) == 5 * 6


def test_changed_weight_changes_the_score(client, winter, version):
    changed = client.put(f"/api/semesters/{winter.id}/rules/teaching_day", json={"enabled": True, "weight": 2})

    assert changed.status_code == 200
    assert (changed.json()["weight"], changed.json()["default_weight"]) == (2, 6)
    assert score(client, version) == (5 + 9) * 2
    assert client.get(f"/api/semesters/{winter.id}/rules").json()[2]["weight"] == 2


def test_disabled_rule_leaves_the_score(client, winter, version):
    client.put(f"/api/semesters/{winter.id}/rules/teaching_day", json={"enabled": False, "weight": 6})

    assert score(client, version) == 0
    assert client.get(f"/api/semesters/{winter.id}/rules").json()[2]["enabled"] is False


def test_rule_is_stored_once_per_semester(client, session, winter):
    for weight in (2, 3):
        client.put(f"/api/semesters/{winter.id}/rules/group_gaps", json={"enabled": True, "weight": weight})

    rows = session.scalars(select(Constraint).where(Constraint.type == "group_gaps")).all()
    assert [(row.semester_id, row.weight, row.is_hard) for row in rows] == [(winter.id, 3, False)]


def test_daily_limits_can_be_changed(client, winter):
    body = {"enabled": True, "weight": 2, "parameters": {"group_limit": 7, "teacher_limit": 5}}

    changed = client.put(f"/api/semesters/{winter.id}/rules/daily_limit", json=body)

    assert changed.json()["parameters"] == {"group_limit": 7, "teacher_limit": 5}


@pytest.mark.parametrize(
    "body",
    [
        {"enabled": True, "weight": -1},
        {"enabled": True, "weight": 101},
        {"enabled": True, "weight": 3, "parameters": {"group_limit": 0}},
        {"enabled": True, "weight": 3, "parameters": {"nepoznat": 1}},
    ],
)
def test_invalid_rule_is_rejected_and_nothing_is_stored(client, session, winter, body):
    response = client.put(f"/api/semesters/{winter.id}/rules/daily_limit", json=body)

    assert response.status_code == 422
    assert session.scalars(select(Constraint).where(Constraint.type == "daily_limit")).all() == []


def test_unknown_rule_or_semester_is_not_found(client, winter):
    body = {"enabled": True, "weight": 1}

    assert client.put(f"/api/semesters/{winter.id}/rules/time_window", json=body).status_code == 404
    assert client.put(f"/api/semesters/{winter.id}/rules/nepostojece", json=body).status_code == 404
    assert client.put("/api/semesters/0/rules/teaching_day", json=body).status_code == 404
    assert client.get("/api/semesters/0/rules").status_code == 404


def test_change_of_a_rule_is_recorded_once(client, session, winter):
    body = {"enabled": False, "weight": 9}
    client.put(f"/api/semesters/{winter.id}/rules/teacher_gaps", json=body)
    client.put(f"/api/semesters/{winter.id}/rules/teacher_gaps", json=body)

    logs = session.scalars(select(ChangeLog).where(ChangeLog.entity == "rule")).all()
    assert [(log.action, log.subject, log.academic_year) for log in logs] == [("update", "Pauze nastavnika", winter.academic_year)]
    assert logs[0].details == {"from": {"enabled": True, "weight": 4}, "to": {"enabled": False, "weight": 9}}


def test_every_general_type_has_a_default_and_a_reason_for_each_kind():
    assert [kind.name for kind in general.TYPES] == [
        "teacher_gaps",
        "group_gaps",
        "teaching_day",
        "daily_limit",
        "lecture_first",
        "time_of_day",
    ]
    assert all(kind.is_general and kind.reasons for kind in general.TYPES)
    assert not TYPES["time_window"].is_general


# Doba dana


def time_of_day(weight: int = 2, **parameters):
    spec = ConstraintSpec(id=None, type="time_of_day", parameters={"enabled": True, **parameters}, weight=weight)
    return general.time_of_day_rule([spec])


def day_part(rule, start: int, duration: int) -> list[tuple[str, int, int]]:
    cls = ClassSpec(id=1, teacher_id=1, group_ids=(1,), duration=duration)
    return [(finding.kind, finding.slots, finding.penalty) for finding in rule(cls, Spot(0, start, 1))]


def test_time_of_day_counts_the_slots_of_a_class_in_the_late_part_of_the_day():
    rule = time_of_day(late_from=9)

    assert day_part(rule, 6, 3) == []
    assert day_part(rule, 7, 3) == [("late_slot", 1, 2)]
    assert day_part(rule, 9, 3) == [("late_slot", 3, 6)]


def test_time_of_day_counts_the_slots_of_a_class_in_the_early_part_of_the_day():
    rule = time_of_day(early_until=2, late_from=24)

    assert day_part(rule, 0, 3) == [("early_slot", 2, 4)]
    assert day_part(rule, 1, 3) == [("early_slot", 1, 2)]
    assert day_part(rule, 2, 3) == []


def test_time_of_day_can_count_both_ends_of_one_class():
    assert day_part(time_of_day(early_until=1, late_from=3), 0, 4) == [("early_slot", 1, 2), ("late_slot", 1, 2)]


def test_time_of_day_with_weight_zero_counts_without_a_penalty():
    assert day_part(time_of_day(weight=0, late_from=9), 10, 2) == [("late_slot", 2, 0)]


def test_time_of_day_turned_off_finds_nothing():
    spec = ConstraintSpec(id=None, type="time_of_day", parameters={"enabled": False, "late_from": 0}, weight=5)

    assert day_part(general.time_of_day_rule([spec]), 0, 3) == []


def test_weight_zero_is_stored_and_a_weighted_time_of_day_enters_the_score(client, version, winter):
    before = score(client, version)
    zero = client.put(f"/api/semesters/{winter.id}/rules/time_of_day", json={"enabled": True, "weight": 0})
    assert (zero.status_code, zero.json()["weight"]) == (200, 0)
    assert score(client, version) == before

    # Kompajleri su petkom u slotovima 10 i 11: dva kasna slota.
    weighted = client.put(
        f"/api/semesters/{winter.id}/rules/time_of_day",
        json={"enabled": True, "weight": 3, "parameters": {"early_until": 0, "late_from": 9}},
    )
    assert weighted.status_code == 200
    assert score(client, version) == before + 2 * 3
