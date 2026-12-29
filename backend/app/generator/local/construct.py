"""Početni raspored: časovi se smeštaju redom, prvo oni sa najmanje mogućih mesta."""

import random

from app.generator.contract import Mode, SolveSettings
from app.generator.domain import Domains
from app.generator.local.budget import Budget
from app.generator.local.repair import best_spot
from app.generator.local.state import State
from app.scheduling.problem import ClassSpec, Problem


def order(problem: Problem, domains: Domains, rng: random.Random) -> list[ClassSpec]:
    """Nezaključani časovi, najteži prvi: najmanje mogućih mesta, pa najviše zauzetih resursa.

    Časovi koji su po tome jednaki idu slučajnim redom, koji određuje seme.
    """
    classes = [cls for cls in sorted(problem.classes, key=lambda cls: cls.id) if cls.id not in problem.locked]
    rng.shuffle(classes)
    return sorted(classes, key=lambda cls: (len(domains.spots(cls)), -cls.duration * (1 + len(cls.group_ids))))


def construct(
    settings: SolveSettings, state: State, domains: Domains, rng: random.Random, budget: Budget
) -> list[ClassSpec]:
    """Smešta nezaključane časove. Čas bez slobodnog mesta ide na mesto sa najmanje konflikata.

    Vraća časove koji nisu došli na red jer je traženo da pretraga stane.
    """
    problem = state.problem
    waiting = order(problem, domains, rng)

    if settings.mode is Mode.IMPROVE:
        # Polazni smeštaj ostaje gde je, ako je i dalje moguć i slobodan. Ostali časovi se raspoređuju iznova.
        for cls in list(waiting):
            spot = problem.initial.get(cls.id)
            if spot is not None and domains.allows(cls, spot) and state.is_free(cls, spot):
                state.place(cls, spot)
                waiting.remove(cls)

    skipped = []
    for cls in waiting:
        if budget.asked_to_stop():
            skipped.append(cls)
            continue
        free = [spot for spot in domains.spots(cls) if state.is_free(cls, spot)]
        state.place(cls, rng.choice(free) if free else best_spot(state, domains, cls, rng))
    return skipped
