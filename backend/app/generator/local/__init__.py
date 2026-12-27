"""Sopstveni generator, lokalnom pretragom (odeljak 8 specifikacije).

Radi proveru pre pretrage, početni raspored i popravku konflikata. Poboljšanje mekih
ograničenja dolazi posle.
"""

import random

from app.generator.contract import ShouldStop, Solution, SolveSettings, Status, Unplaced, never_stop
from app.generator.domain import LOCKED_BREAKS_RULE, LOCKED_OVERLAP, Domains, why_taken
from app.generator.local.budget import Budget
from app.generator.local.construct import construct
from app.generator.local.repair import repair, settle
from app.generator.local.state import State
from app.scheduling.problem import Problem

STOPPED = "Generisanje je prekinuto pre nego što je čas došao na red."
# Deo vremena i koraka koji sme da potroši popravka konflikata.
REPAIR_SHARE = 0.9


def precheck(problem: Problem, domains: Domains, state: State) -> list[Unplaced]:
    """Šta čini problem nerešivim pre pretrage. Zaključane smeštaje koji mogu da ostanu stavlja u stanje."""
    impossible = [Unplaced(cls.id, domains.why_empty(cls)) for cls in domains.empty() if cls.id not in problem.locked]
    for class_id, spot in sorted(problem.locked.items()):
        cls = problem.class_by_id[class_id]
        if not domains.allows(cls, spot):
            impossible.append(Unplaced(class_id, LOCKED_BREAKS_RULE))
        elif not state.is_free(cls, spot):
            impossible.append(Unplaced(class_id, LOCKED_OVERLAP))
        else:
            state.place(cls, spot)
    return sorted(impossible, key=lambda unplaced: unplaced.class_id)


def solve(problem: Problem, settings: SolveSettings, should_stop: ShouldStop = never_stop) -> Solution:
    budget = Budget(settings, should_stop)
    rng = random.Random(settings.seed)
    domains = Domains(problem)
    state = State(problem)

    impossible = precheck(problem, domains, state)
    if impossible:
        return Solution(placements={}, unplaced=impossible, status=Status.UNSOLVABLE)

    skipped = construct(settings, state, domains, rng, budget)
    # Popravka ne troši sve: ostatak služi da se časovi koji ostanu u konfliktu još jednom vrate.
    repair(state, domains, rng, budget, share=REPAIR_SHARE)

    # Ishod nikad nema tvrd prekršaj: časovi koji su ostali u konfliktu izlaze iz rasporeda.
    out = settle(state, domains, rng, budget)
    unplaced = [Unplaced(cls.id, why_taken(state.occupancy, cls, domains.spots(cls))) for cls in out]
    unplaced += [Unplaced(cls.id, STOPPED) for cls in skipped]
    unplaced.sort(key=lambda unplaced: unplaced.class_id)
    return Solution(
        placements=dict(state.placements), unplaced=unplaced, status=Status.PARTIAL if unplaced else Status.COMPLETE
    )
