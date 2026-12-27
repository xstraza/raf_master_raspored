"""Sopstveni generator: ocena koju vodi uz poteze i simulirano kaljenje."""

import random

import pytest

from app.constraints import with_defaults
from app.constraints.evaluator import evaluate_schedule
from app.generator import SolveSettings, Status
from app.generator.contract import Mode
from app.generator.domain import Domains
from app.generator.local import solve
from app.generator.local.anneal import Annealer
from app.generator.local.budget import Budget
from app.generator.local.cost import SoftCost
from app.scheduling.occupancy import Occupancy
from app.scheduling.problem import ClassSpec, ConstraintSpec, Problem, RoomSpec, Spot

ROOMS = (RoomSpec(id=1, capacity=2), RoomSpec(id=2, capacity=2), RoomSpec(id=3, capacity=4, room_type="amfiteatar"))


def window(id: int, teacher: int, kind: str, cells: list, weight: int = 1) -> ConstraintSpec:
    parameters = {"subject": "teacher", "subject_id": teacher, "kind": kind, "cells": cells}
    return ConstraintSpec(id=id, type="time_window", parameters=parameters, weight=weight, is_hard=kind == "unavailable")


def faculty(seed: int = 0, classes: int = 24) -> Problem:
    """Mali fakultet: četiri nastavnika, pet grupa, šest predmeta sa predavanjima i vežbama, i sva pravila."""
    rng = random.Random(seed)
    specs = []
    for id in range(1, classes + 1):
        groups = tuple(sorted(rng.sample(range(5), rng.randint(1, 2))))
        specs.append(
            ClassSpec(
                id=id,
                teacher_id=id % 4,
                group_ids=groups,
                duration=rng.randint(1, 3),
                size=len(groups),
                course_id=id % 6,
                class_type="lecture" if id % 3 == 0 else "exercise",
            )
        )
    windows = (
        window(1, 0, "avoid", [[0, slot] for slot in range(4)], weight=3),
        window(2, 1, "prefer", [[1, slot] for slot in range(8)] + [[2, slot] for slot in range(8)], weight=2),
        window(3, 2, "unavailable", [[4, slot] for slot in range(8)]),
    )
    return Problem(
        days=(0, 1, 2, 3, 4), slots_per_day=8, rooms=ROOMS, classes=tuple(specs), constraints=with_defaults(windows)
    )


def settings(max_steps: int | None = 4000, **more) -> SolveSettings:
    return SolveSettings(max_steps=max_steps, **more)


def started(given: Problem, seed: int) -> Annealer:
    """Kaljenje nad početnim rasporedom bez konflikata."""
    placements = solve(given, settings(seed=seed, max_steps=0)).placements
    return Annealer(given, Domains(given), placements, random.Random(seed))


def score(given: Problem, placements: dict[int, Spot]) -> int:
    return evaluate_schedule(given, placements).score


@pytest.mark.parametrize("seed", range(10))
def test_cost_of_a_schedule_equals_the_score_of_the_evaluator(seed):
    given = faculty(seed)
    placements = solve(given, settings(seed=seed, max_steps=0)).placements
    occupancy = Occupancy(given)
    for class_id, spot in placements.items():
        occupancy.add(given.class_by_id[class_id], spot)

    cost = SoftCost(given, occupancy, placements)

    assert cost.total == score(given, placements)
    assert cost.total > 0


@pytest.mark.parametrize("seed", range(10))
def test_cost_kept_through_the_moves_equals_the_score_of_the_evaluator(seed):
    given = faculty(seed)
    annealer = started(given, seed)

    # Na visokoj temperaturi se prihvata skoro svaki potez, pa se rasporedom prolazi u svim pravcima.
    annealer.run(Budget(settings(max_steps=3000), lambda: False), start=50.0, end=50.0)

    assert annealer.accepted > 100
    assert annealer.cost.total == score(given, annealer.placements)
    assert annealer.best_cost == score(given, annealer.best)
    assert annealer.cost.total == sum(annealer.cost.placement_cost.values()) + sum(
        annealer.cost.day_cost.values()
    ) + sum(annealer.cost.pair_cost.values())


@pytest.mark.parametrize("seed", range(10))
def test_moves_never_make_a_hard_violation(seed):
    given = faculty(seed)
    annealer = started(given, seed)

    annealer.run(Budget(settings(max_steps=3000), lambda: False), start=50.0, end=50.0)

    assert evaluate_schedule(given, annealer.placements).hard_violations == 0
    assert evaluate_schedule(given, annealer.best).hard_violations == 0


@pytest.mark.parametrize("seed", range(5))
def test_result_is_not_worse_than_the_schedule_after_repair(seed):
    given = faculty(seed)
    before = solve(given, settings(seed=seed, max_steps=0))

    after = solve(given, settings(seed=seed, max_steps=20000))

    assert (before.status, after.status) == (Status.COMPLETE, Status.COMPLETE)
    assert score(given, after.placements) < score(given, before.placements)
    assert evaluate_schedule(given, after.placements).hard_violations == 0


def test_result_is_the_best_schedule_seen_not_the_last_one():
    given = faculty(1)
    annealer = started(given, 1)

    annealer.run(Budget(settings(max_steps=5000), lambda: False), start=50.0, end=50.0)

    assert annealer.best_cost <= annealer.cost.total
    assert annealer.best_cost < score(given, solve(given, settings(seed=1, max_steps=0)).placements)


def test_same_seed_and_step_limit_give_the_same_solution():
    given = faculty(2)

    assert solve(given, settings(seed=5)) == solve(given, settings(seed=5))
    assert solve(given, settings(seed=5)) != solve(given, settings(seed=6))


def test_locked_class_is_never_moved():
    given = faculty(3)
    free = solve(given, settings(seed=3, max_steps=0)).placements
    locked = {id: free[id] for id in (2, 9, 17)}
    given = Problem(given.days, given.slots_per_day, given.rooms, given.classes, given.constraints, locked=locked)

    solution = solve(given, settings(seed=4, max_steps=20000))

    assert {id: solution.placements[id] for id in locked} == locked
    assert evaluate_schedule(given, solution.placements).hard_violations == 0


def test_improve_mode_never_returns_a_worse_schedule_than_the_initial_one():
    given = faculty(4)
    initial = solve(given, settings(seed=4, max_steps=20000)).placements
    again = Problem(given.days, given.slots_per_day, given.rooms, given.classes, given.constraints, initial=initial)

    for seed in range(5):
        improved = solve(again, settings(seed=seed, mode=Mode.IMPROVE, max_steps=3000))
        assert score(again, improved.placements) <= score(again, initial)
        assert evaluate_schedule(again, improved.placements).hard_violations == 0


# Mali primeri sa poznatim najboljim rešenjem.


def small(*classes: ClassSpec, constraints: tuple[ConstraintSpec, ...] = ()) -> Problem:
    return Problem(
        days=(0, 1, 2), slots_per_day=6, rooms=(RoomSpec(id=1), RoomSpec(id=2)), classes=classes,
        constraints=with_defaults(constraints),
    )


@pytest.mark.parametrize("seed", range(5))
def test_classes_of_one_teacher_and_group_end_up_on_one_day_without_a_gap(seed):
    given = small(*(ClassSpec(id=id, teacher_id=1, group_ids=(10,), duration=2) for id in (1, 2, 3)))

    solution = solve(given, settings(seed=seed, max_steps=20000))

    spots = sorted(solution.placements.values())
    assert len({spot.day for spot in spots}) == 1
    assert [spot.start_slot for spot in spots] == [0, 2, 4]
    # Jedan nastavni dan nastavnika i jedan grupe, bez pauza i bez slotova preko granice.
    assert score(given, solution.placements) == 6 + 6


@pytest.mark.parametrize("seed", range(5))
def test_lecture_ends_up_before_the_exercises(seed):
    given = small(
        ClassSpec(id=1, teacher_id=1, group_ids=(10,), duration=2, course_id=7, class_type="exercise"),
        ClassSpec(id=2, teacher_id=2, group_ids=(10,), duration=2, course_id=7, class_type="lecture"),
    )

    solution = solve(given, settings(seed=seed, max_steps=20000))

    lecture, exercise = solution.placements[2], solution.placements[1]
    assert (lecture.day, lecture.start_slot + 2) == (exercise.day, exercise.start_slot)
    # Po jedan nastavni dan dva nastavnika i grupe.
    assert score(given, solution.placements) == 3 * 6


@pytest.mark.parametrize("seed", range(5))
def test_class_leaves_the_cells_its_teacher_would_rather_avoid(seed):
    avoid = window(1, 1, "avoid", [[day, slot] for day in (0, 1) for slot in range(6)] + [[2, 0], [2, 1]], weight=5)
    given = small(ClassSpec(id=1, teacher_id=1, group_ids=(), duration=2), constraints=(avoid,))

    solution = solve(given, settings(seed=seed, max_steps=5000))

    spot = solution.placements[1]
    assert spot.day == 2 and spot.start_slot >= 2
    assert score(given, solution.placements) == 6


def test_time_limit_ends_the_search():
    given = faculty(5)

    solution = solve(given, SolveSettings(time_limit_seconds=0.2))

    assert solution.status is Status.COMPLETE
    assert evaluate_schedule(given, solution.placements).hard_violations == 0


def test_stop_ends_the_search_and_returns_a_valid_schedule():
    given = faculty(6)
    calls = iter([False] * 60 + [True] * 1000)

    solution = solve(given, SolveSettings(), lambda: next(calls))

    assert evaluate_schedule(given, solution.placements).hard_violations == 0
