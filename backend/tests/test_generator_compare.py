"""Tabela poređenja generatora sa postojećim rasporedom."""

from app.constraints.evaluator import evaluate_schedule
from app.generator.compare import row, table
from app.scheduling.problem import ClassSpec, ConstraintSpec, Problem, RoomSpec, Spot


def test_table_has_a_row_per_run_and_a_column_per_rule():
    classes = (ClassSpec(id=1, teacher_id=1, group_ids=(1,), duration=1), ClassSpec(id=2, teacher_id=1, group_ids=(1,), duration=1))
    rules = (ConstraintSpec(id=None, type="teacher_gaps", parameters={}, weight=4),)
    problem = Problem(days=(0,), slots_per_day=4, rooms=(RoomSpec(id=1),), classes=classes, constraints=rules)
    apart = evaluate_schedule(problem, {1: Spot(0, 0, 1), 2: Spot(0, 3, 1)})
    together = evaluate_schedule(problem, {1: Spot(0, 0, 1), 2: Spot(0, 1, 1)})

    rows = [row("postojeći", apart, 2, None), row("seme 1", together, 2, 1.0)]

    assert (rows[0]["score"], rows[0]["rules"]) == (8, {"teacher_gap": {"units": 2, "penalty": 8}})
    assert (rows[1]["score"], rows[1]["hard"], rows[1]["rules"]) == (0, 0, {})
    assert table(rows, 2).splitlines() == [
        "| pokretanje | časova | tvrdih | ocena | teacher_gap |",
        "|---|---|---|---|---|",
        "| postojeći | 2/2 | 0 | 8 | 8 |",
        "| seme 1 | 2/2 | 0 | 0 | 0 |",
    ]
