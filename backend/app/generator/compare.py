"""Poređenje generatora sa postojećim rasporedom: više pokretanja ispočetka, svako sa svojim semenom.

    python -m app.generator.compare --seeds 10 --time 60

Čita podatke semestra i ništa ne upisuje. Ishod je tabela po semenu i po pravilu, uz polaznu ocenu
konačne verzije. Pokretanja idu uporedo, svako u svom procesu, pa ih ne treba biti više nego jezgara.
"""

import argparse
import json
import statistics
import time
from concurrent.futures import ProcessPoolExecutor

from sqlalchemy import select

from app.api.occupancy import final_version
from app.constraints.evaluator import Evaluation, evaluate_schedule
from app.db import SessionLocal
from app.generator import local
from app.generator.contract import SolveSettings
from app.models import Semester, Term
from app.scheduling.loading import load_placements, load_problem, spot_of
from app.scheduling.problem import Problem, Spot


def load(semester_id: int | None) -> tuple[Problem, dict[int, Spot], str]:
    """Problem semestra i smeštaji njegove konačne verzije. Bez izbora je to najnoviji semestar."""
    with SessionLocal() as session:
        # Isti redosled kao u interfejsu: najnovija godina, a u njoj zimski pre letnjeg.
        newest = sorted(session.scalars(select(Semester)), key=lambda s: (s.academic_year, s.term is Term.WINTER))
        semester = session.get(Semester, semester_id) if semester_id else (newest[-1] if newest else None)
        if semester is None:
            raise SystemExit("Semestar ne postoji.")
        final = final_version(session, semester.id)
        placements = {} if final is None else {p.class_session_id: spot_of(p) for p in load_placements(session, final)}
        return load_problem(session, semester), placements, f"{semester.academic_year} {semester.term.value}"


def row(label: str, evaluation: Evaluation, placed: int, seconds: float | None) -> dict:
    soft = [rule for rule in evaluation.by_rule() if not rule.is_hard]
    return {
        "label": label,
        "seconds": seconds,
        "placed": placed,
        "hard": evaluation.hard_violations,
        "score": evaluation.score,
        "rules": {rule.kind: {"units": rule.units, "penalty": rule.penalty} for rule in soft},
    }


def run(job: tuple[int | None, int, float]) -> dict:
    semester_id, seed, limit = job
    problem, _, _ = load(semester_id)
    began = time.monotonic()
    solution = local.solve(problem, SolveSettings(time_limit_seconds=limit, seed=seed))
    seconds = time.monotonic() - began
    return row(f"seme {seed}", evaluate_schedule(problem, solution.placements), len(solution.placements), seconds)


def table(rows: list[dict], classes: int) -> str:
    kinds = sorted({kind for item in rows for kind in item["rules"]}, key=lambda kind: -rows[0]["rules"].get(kind, {}).get("penalty", 0))
    head = ["pokretanje", "časova", "tvrdih", "ocena", *kinds]
    lines = ["| " + " | ".join(head) + " |", "|" + "---|" * len(head)]
    for item in rows:
        cells = [item["label"], f"{item['placed']}/{classes}", str(item["hard"]), str(item["score"])]
        cells += [str(item["rules"].get(kind, {}).get("penalty", 0)) for kind in kinds]
        lines.append("| " + " | ".join(cells) + " |")
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--semester", type=int, default=None, help="id semestra; bez njega najnoviji")
    parser.add_argument("--seeds", type=int, default=10, help="broj pokretanja, sa semenima 1..N")
    parser.add_argument("--time", type=float, default=60.0, help="vremensko ograničenje jednog pokretanja, u sekundama")
    parser.add_argument("--parallel", type=int, default=5, help="koliko pokretanja ide uporedo")
    parser.add_argument("--json", action="store_true", help="ishod kao JSON umesto tabele")
    args = parser.parse_args()

    problem, existing, name = load(args.semester)
    rows = []
    if existing:
        rows.append(row("postojeći", evaluate_schedule(problem, existing), len(existing), None))
    jobs = [(args.semester, seed, args.time) for seed in range(1, args.seeds + 1)]
    with ProcessPoolExecutor(max_workers=args.parallel) as pool:
        rows += list(pool.map(run, jobs))

    if args.json:
        print(json.dumps(rows, ensure_ascii=False))
        return
    scores = [item["score"] for item in rows if item["seconds"] is not None]
    print(f"{name}: {len(problem.classes)} časova, {args.seeds} pokretanja po {args.time:g} s\n")
    print(table(rows, len(problem.classes)))
    print(
        f"\nocena: najbolja {min(scores)}, medijana {statistics.median(scores):g}, najgora {max(scores)}, "
        f"raspon {max(scores) - min(scores)}"
    )


if __name__ == "__main__":
    main()
