"""Ugovor generatora i lažni generator: prvo slobodno moguće mesto, bez mekih ograničenja."""

from app.constraints.evaluator import evaluate_schedule
from app.generator import FAKE, GENERATORS, SolveSettings, Status
from app.generator.domain import Domains
from app.generator.fake import solve
from app.scheduling.occupancy import Occupancy
from app.scheduling.problem import ClassSpec, ConstraintSpec, Problem, RoomSpec, Spot

LAB, HALL, ONLINE_ROOM = 1, 2, 3
ROOMS = (
    RoomSpec(id=LAB, capacity=1, room_type="računarska učionica"),
    RoomSpec(id=HALL, capacity=4, room_type="amfiteatar"),
)
SETTINGS = SolveSettings()


def lesson(id: int, teacher: int = 1, groups: tuple[int, ...] = (), duration: int = 2, **more) -> ClassSpec:
    return ClassSpec(id=id, teacher_id=teacher, group_ids=groups, duration=duration, size=len(groups), **more)


def problem(*classes: ClassSpec, days=(0, 1), slots_per_day=4, rooms=ROOMS, **more) -> Problem:
    return Problem(days=days, slots_per_day=slots_per_day, rooms=rooms, classes=classes, **more)


def unavailable(teacher: int, cells: list) -> ConstraintSpec:
    parameters = {"subject": "teacher", "subject_id": teacher, "kind": "unavailable", "cells": cells}
    return ConstraintSpec(id=1, type="time_window", parameters=parameters, is_hard=True)


def hard_violations(given: Problem, placements: dict[int, Spot]) -> int:
    return evaluate_schedule(given, placements).hard_violations


def test_fake_generator_is_registered_behind_the_contract():
    assert GENERATORS[FAKE] is solve


def test_each_class_goes_to_the_first_free_spot():
    given = problem(lesson(1, teacher=1), lesson(2, teacher=1), lesson(3, teacher=2))

    solution = solve(given, SETTINGS)

    # Časovi istog nastavnika idu jedan za drugim. Čas drugog nastavnika staje pored prvog, u drugu učionicu.
    assert solution.placements == {1: Spot(0, 0, LAB), 2: Spot(0, 2, LAB), 3: Spot(0, 0, HALL)}
    assert (solution.unplaced, solution.status) == ([], Status.COMPLETE)
    assert hard_violations(given, solution.placements) == 0


def test_class_goes_only_to_a_room_that_fits_it():
    given = problem(
        lesson(1, groups=(10, 11)),
        lesson(2, teacher=2, required_room_type="amfiteatar"),
        lesson(3, teacher=3, required_equipment=frozenset({"projektor"})),
        rooms=(*ROOMS, RoomSpec(id=4, capacity=1, equipment=frozenset({"projektor"}))),
    )

    solution = solve(given, SETTINGS)

    # Prvi čas je prevelik za računarsku učionicu, drugi traži amfiteatar, a treći opremu koju ima samo učionica 4.
    assert solution.placements == {1: Spot(0, 0, HALL), 2: Spot(0, 2, HALL), 3: Spot(0, 0, 4)}


def test_classes_of_one_group_do_not_overlap():
    given = problem(lesson(1, teacher=1, groups=(10,)), lesson(2, teacher=2, groups=(10,)))

    solution = solve(given, SETTINGS)

    assert solution.placements == {1: Spot(0, 0, LAB), 2: Spot(0, 2, LAB)}


def test_class_avoids_the_cells_in_which_its_teacher_cannot_teach():
    given = problem(lesson(1), constraints=(unavailable(1, [[0, 0], [0, 3], [1, 1]]),))

    solution = solve(given, SETTINGS)

    # U ponedeljak staje samo u slotove 1 i 2.
    assert solution.placements == {1: Spot(0, 1, LAB)}


def test_soft_constraints_are_ignored():
    avoid = ConstraintSpec(
        id=2, type="time_window", parameters={"subject": "teacher", "subject_id": 1, "kind": "avoid", "cells": [[0, 0]]}, weight=5
    )

    assert solve(problem(lesson(1), constraints=(avoid,)), SETTINGS).placements == {1: Spot(0, 0, LAB)}


def test_locked_placements_stay_and_the_rest_goes_around_them():
    given = problem(lesson(1, teacher=1), lesson(2, teacher=1), locked={2: Spot(0, 0, HALL)})

    solution = solve(given, SETTINGS)

    assert solution.placements == {2: Spot(0, 0, HALL), 1: Spot(0, 2, LAB)}
    assert solution.status is Status.COMPLETE


def test_class_that_does_not_fit_is_reported_with_a_reason():
    # Jedan dan od četiri slota, a nastavnik ima tri časa od po dva slota.
    given = problem(lesson(1), lesson(2), lesson(3), days=(0,))

    solution = solve(given, SETTINGS)

    assert sorted(solution.placements) == [1, 2]
    assert [(u.class_id, u.reason) for u in solution.unplaced] == [
        (
            3,
            "Sva moguća mesta su zauzeta. Od 6 mesta nastavnik je zauzet na 6, neka grupa na 0, a učionica na 3.",
        )
    ]
    assert solution.status is Status.PARTIAL
    assert hard_violations(given, solution.placements) == 0


def test_class_without_any_possible_room_makes_the_problem_unsolvable():
    given = problem(lesson(1), lesson(2, teacher=2, required_room_type="studio"))

    solution = solve(given, SETTINGS)

    assert solution.placements == {1: Spot(0, 0, LAB)}
    assert [(u.class_id, u.reason) for u in solution.unplaced] == [
        (2, "Nijedna učionica ne odgovara času po tipu, opremi i kapacitetu.")
    ]
    assert solution.status is Status.UNSOLVABLE


def test_class_without_any_possible_time_makes_the_problem_unsolvable():
    cells = [[day, slot] for day in (0, 1) for slot in (1, 2)]
    given = problem(lesson(1, duration=3), constraints=(unavailable(1, cells),))

    solution = solve(given, SETTINGS)

    assert [(u.class_id, u.reason) for u in solution.unplaced] == [
        (1, "Tvrda ograničenja ne ostavljaju nijedan termin u kom čas staje u dan.")
    ]
    assert solution.status is Status.UNSOLVABLE


def test_class_longer_than_the_day_has_no_possible_time():
    solution = solve(problem(lesson(1, duration=5)), SETTINGS)

    assert (solution.placements, solution.status) == ({}, Status.UNSOLVABLE)


def test_locked_placements_in_conflict_stop_the_run():
    given = problem(
        lesson(1, teacher=1), lesson(2, teacher=1), lesson(3, teacher=2), locked={1: Spot(0, 0, LAB), 2: Spot(0, 1, HALL)}
    )

    solution = solve(given, SETTINGS)

    assert solution.placements == {}
    assert [(u.class_id, u.reason) for u in solution.unplaced] == [
        (2, "Zaključani smeštaj se preklapa sa drugim zaključanim smeštajem.")
    ]
    assert solution.status is Status.UNSOLVABLE


def test_locked_placement_that_breaks_a_hard_rule_stops_the_run():
    given = problem(lesson(1, required_room_type="amfiteatar"), locked={1: Spot(0, 0, LAB)})

    solution = solve(given, SETTINGS)

    assert [(u.class_id, u.reason) for u in solution.unplaced] == [(1, "Zaključani smeštaj krši tvrdo ograničenje.")]
    assert solution.status is Status.UNSOLVABLE


def test_generator_stops_when_asked_and_reports_the_rest():
    calls = iter([False, True, True])

    solution = solve(problem(lesson(1), lesson(2), lesson(3)), SETTINGS, lambda: next(calls))

    assert sorted(solution.placements) == [1]
    assert [(u.class_id, u.reason) for u in solution.unplaced] == [
        (2, "Generisanje je prekinuto pre nego što je čas došao na red."),
        (3, "Generisanje je prekinuto pre nego što je čas došao na red."),
    ]
    assert solution.status is Status.PARTIAL


def test_same_input_gives_the_same_solution():
    given = problem(*(lesson(id, teacher=id % 3, groups=(id % 2,)) for id in range(1, 7)), days=(0, 1, 2))

    assert solve(given, SETTINGS) == solve(given, SETTINGS)


def test_online_class_does_not_wait_for_the_online_room():
    rooms = (RoomSpec(id=ONLINE_ROOM, capacity=1, room_type="online"),)
    given = problem(
        lesson(1, teacher=1, groups=(10, 11), required_room_type="online"),
        lesson(2, teacher=2, groups=(12,), required_room_type="online"),
        rooms=rooms,
    )

    assert solve(given, SETTINGS).placements == {1: Spot(0, 0, ONLINE_ROOM), 2: Spot(0, 0, ONLINE_ROOM)}


def test_possible_spots_leave_out_rooms_and_times_that_break_a_hard_rule():
    cls = lesson(1, duration=3, required_room_type="amfiteatar")
    given = problem(cls, constraints=(unavailable(1, [[0, 0]]),))
    domains = Domains(given)

    assert domains.spots(cls) == [Spot(0, 1, HALL), Spot(1, 0, HALL), Spot(1, 1, HALL)]
    assert domains.allows(cls, Spot(0, 1, HALL))
    assert not domains.allows(cls, Spot(0, 0, HALL))
    assert not domains.allows(cls, Spot(0, 1, LAB))
    assert not domains.allows(cls, Spot(0, 2, HALL))
    assert not domains.allows(cls, Spot(5, 0, HALL))


def test_occupancy_counts_clashes_before_a_class_is_added():
    first, second = lesson(1, teacher=1, groups=(10,)), lesson(2, teacher=1, groups=(10, 11))
    given = problem(first, second)
    occupancy = Occupancy(given)
    occupancy.add(first, Spot(0, 0, LAB))

    assert occupancy.is_free(second, Spot(0, 2, LAB))
    assert occupancy.clashes(second, Spot(0, 2, LAB)) == 0
    assert not occupancy.is_free(second, Spot(0, 1, HALL))
    # Jedan zajednički slot: zauzeti su nastavnik i grupa, a učionica je druga.
    assert occupancy.clashes(second, Spot(0, 1, HALL)) == 2
    # Dva zajednička slota u istoj učionici: nastavnik, grupa i učionica u oba.
    assert occupancy.clashes(second, Spot(0, 0, LAB)) == 6
