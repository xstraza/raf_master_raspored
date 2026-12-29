"""Sopstveni generator: provera pre pretrage i početni raspored."""

import random

import pytest

from app.constraints.evaluator import evaluate_schedule
from app.generator import GENERATORS, LOCAL, SolveSettings, Status
from app.generator.contract import Mode
from app.generator.domain import Domains
from app.generator.local import solve
from app.generator.local.construct import order
from app.scheduling.problem import ClassSpec, ConstraintSpec, Problem, RoomSpec, Spot

LAB, HALL = 1, 2
ROOMS = (
    RoomSpec(id=LAB, capacity=1, room_type="računarska učionica"),
    RoomSpec(id=HALL, capacity=4, room_type="amfiteatar"),
)


def lesson(id: int, teacher: int = 1, groups: tuple[int, ...] = (), duration: int = 2, **more) -> ClassSpec:
    return ClassSpec(id=id, teacher_id=teacher, group_ids=groups, duration=duration, size=len(groups), **more)


def problem(*classes: ClassSpec, days=(0, 1), slots_per_day=4, rooms=ROOMS, **more) -> Problem:
    return Problem(days=days, slots_per_day=slots_per_day, rooms=rooms, classes=classes, **more)


def unavailable(teacher: int, cells: list) -> ConstraintSpec:
    parameters = {"subject": "teacher", "subject_id": teacher, "kind": "unavailable", "cells": cells}
    return ConstraintSpec(id=teacher, type="time_window", parameters=parameters, is_hard=True)


def week(seed: int = 0) -> Problem:
    """Tri nastavnika, četiri grupe i dvanaest časova u nedelji od pet dana po šest slotova."""
    rng = random.Random(seed)
    classes = tuple(
        lesson(id, teacher=id % 3, groups=tuple(rng.sample(range(4), rng.randint(1, 2))), duration=rng.randint(1, 3))
        for id in range(1, 13)
    )
    return problem(*classes, days=(0, 1, 2, 3, 4), slots_per_day=6)


def test_own_generator_is_registered_behind_the_contract():
    assert GENERATORS[LOCAL] is solve


@pytest.mark.parametrize("seed", range(5))
def test_every_class_is_placed_without_a_hard_violation(seed):
    given = week()

    solution = solve(given, SolveSettings(seed=seed))

    assert (solution.status, solution.unplaced) == (Status.COMPLETE, [])
    assert sorted(solution.placements) == list(range(1, 13))
    assert evaluate_schedule(given, solution.placements).hard_violations == 0


def test_same_input_and_seed_give_the_same_solution():
    assert solve(week(), SolveSettings(seed=7)) == solve(week(), SolveSettings(seed=7))


def test_another_seed_gives_another_solution():
    solutions = {tuple(sorted(solve(week(), SolveSettings(seed=seed)).placements.items())) for seed in range(5)}

    assert len(solutions) > 1


def test_classes_with_the_fewest_possible_spots_go_first():
    free = lesson(1, teacher=1)
    needs_hall = lesson(2, teacher=2, required_room_type="amfiteatar")
    busy_teacher = lesson(3, teacher=3, required_room_type="amfiteatar")
    long = lesson(4, teacher=4, groups=(10, 11), duration=4)
    given = problem(free, needs_hall, busy_teacher, long, constraints=(unavailable(3, [[0, 0], [0, 1], [0, 2], [0, 3]]),))
    domains = Domains(given)

    assert [len(domains.spots(cls)) for cls in (free, needs_hall, busy_teacher, long)] == [12, 6, 3, 2]
    assert [cls.id for cls in order(given, domains, random.Random(0))] == [4, 3, 2, 1]


def test_the_hardest_class_gets_its_only_spot_before_others_take_it():
    # Čas 9 traje ceo dan, traži amfiteatar, a nastavnik utorkom ne može: ima samo jedno moguće mesto.
    # Ostali časovi mogu bilo gde, pa bi mu ga, da idu prvi, često zauzeli.
    given = problem(
        *(lesson(id, teacher=id) for id in (1, 2, 3)),
        lesson(9, teacher=9, duration=4, required_room_type="amfiteatar"),
        constraints=(unavailable(9, [[1, slot] for slot in range(4)]),),
    )

    for seed in range(20):
        solution = solve(given, SolveSettings(seed=seed))
        assert solution.status is Status.COMPLETE
        assert solution.placements[9] == Spot(0, 0, HALL)
        assert evaluate_schedule(given, solution.placements).hard_violations == 0


def test_class_without_a_possible_spot_stops_the_run_before_the_search():
    given = problem(
        lesson(1),
        lesson(2, teacher=2, required_room_type="studio"),
        lesson(3, teacher=3, duration=5),
    )

    solution = solve(given, SolveSettings())

    assert solution.placements == {}
    assert [(u.class_id, u.reason) for u in solution.unplaced] == [
        (2, "Nijedna učionica ne odgovara času po tipu, opremi i kapacitetu."),
        (3, "Tvrda ograničenja ne ostavljaju nijedan termin u kom čas staje u dan."),
    ]
    assert solution.status is Status.UNSOLVABLE


def test_locked_placements_in_conflict_stop_the_run_before_the_search():
    given = problem(lesson(1), lesson(2), lesson(3, teacher=2), locked={1: Spot(0, 0, LAB), 2: Spot(0, 1, HALL)})

    solution = solve(given, SolveSettings())

    assert solution.placements == {}
    assert [(u.class_id, u.reason) for u in solution.unplaced] == [
        (2, "Zaključani smeštaj se preklapa sa drugim zaključanim smeštajem.")
    ]
    assert solution.status is Status.UNSOLVABLE


def test_locked_placements_stay_where_they_are():
    locked = {3: Spot(4, 3, HALL), 7: Spot(0, 0, LAB)}
    given = week()
    given = Problem(given.days, given.slots_per_day, given.rooms, given.classes, locked=locked)

    for seed in range(5):
        solution = solve(given, SolveSettings(seed=seed))
        assert {id: solution.placements[id] for id in locked} == locked
        assert evaluate_schedule(given, solution.placements).hard_violations == 0


def test_class_without_a_free_spot_is_reported_with_who_is_taken():
    # Jedan dan od četiri slota, a nastavnik ima tri časa od po dva slota.
    given = problem(lesson(1), lesson(2), lesson(3), days=(0,))

    solution = solve(given, SolveSettings())

    assert len(solution.placements) == 2
    assert solution.status is Status.PARTIAL
    assert len(solution.unplaced) == 1
    assert solution.unplaced[0].reason.startswith("Sva moguća mesta su zauzeta. Od 6 mesta nastavnik je zauzet na 6")
    assert evaluate_schedule(given, solution.placements).hard_violations == 0


def test_improve_mode_keeps_the_initial_placements_that_are_still_possible():
    given = week()
    first = solve(given, SolveSettings(seed=1)).placements
    initial = {id: spot for id, spot in first.items() if id != 5}
    again = Problem(given.days, given.slots_per_day, given.rooms, given.classes, initial=initial)

    solution = solve(again, SolveSettings(seed=99, mode=Mode.IMPROVE))

    assert {id: solution.placements[id] for id in initial} == initial
    assert solution.status is Status.COMPLETE
    assert evaluate_schedule(again, solution.placements).hard_violations == 0


def test_improve_mode_replaces_an_initial_placement_that_is_no_longer_possible():
    given = problem(lesson(1), lesson(2), initial={1: Spot(0, 0, LAB), 2: Spot(0, 1, HALL)})

    solution = solve(given, SolveSettings(mode=Mode.IMPROVE))

    # Drugi polazni smeštaj se preklapa sa prvim, pa čas dobija novo mesto.
    assert solution.placements[1] == Spot(0, 0, LAB)
    assert solution.placements[2] != Spot(0, 1, HALL)
    assert evaluate_schedule(given, solution.placements).hard_violations == 0


def test_scratch_mode_ignores_the_initial_placements():
    given = problem(lesson(1), initial={1: Spot(1, 2, HALL)}, days=(0, 1, 2, 3, 4))

    placed = {solve(given, SolveSettings(seed=seed)).placements[1] for seed in range(20)}

    assert len(placed) > 1


def test_generator_stops_when_asked_and_reports_the_rest():
    calls = iter([False] * 4 + [True] * 100)

    solution = solve(week(), SolveSettings(), lambda: next(calls))

    assert len(solution.placements) == 4
    assert len(solution.unplaced) == 8
    assert {u.reason for u in solution.unplaced} == {"Generisanje je prekinuto pre nego što je čas došao na red."}
    assert solution.status is Status.PARTIAL
