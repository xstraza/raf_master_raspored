"""Početni raspored: časovi se smeštaju redom, prvo oni sa najmanje mogućih mesta."""

import random

from app.generator.contract import Mode, ShouldStop, SolveSettings, Unplaced
from app.generator.domain import Domains, why_taken
from app.scheduling.occupancy import Occupancy
from app.scheduling.problem import ClassSpec, Problem, Spot

STOPPED = "Generisanje je prekinuto pre nego što je čas došao na red."


def order(problem: Problem, domains: Domains, rng: random.Random) -> list[ClassSpec]:
    """Nezaključani časovi, najteži prvi: najmanje mogućih mesta, pa najviše zauzetih resursa.

    Časovi koji su po tome jednaki idu slučajnim redom, koji određuje seme.
    """
    classes = [cls for cls in sorted(problem.classes, key=lambda cls: cls.id) if cls.id not in problem.locked]
    rng.shuffle(classes)
    return sorted(classes, key=lambda cls: (len(domains.spots(cls)), -cls.duration * (1 + len(cls.group_ids))))


def construct(
    problem: Problem,
    settings: SolveSettings,
    domains: Domains,
    occupancy: Occupancy,
    placements: dict[int, Spot],
    rng: random.Random,
    should_stop: ShouldStop,
) -> list[Unplaced]:
    """Dopunjava `placements` i tabele zauzeća. Vraća časove za koje nema slobodnog mesta."""
    waiting = order(problem, domains, rng)

    if settings.mode is Mode.IMPROVE:
        # Polazni smeštaj ostaje gde je, ako je i dalje moguć i slobodan. Ostali časovi se raspoređuju iznova.
        for cls in list(waiting):
            spot = problem.initial.get(cls.id)
            if spot is not None and domains.allows(cls, spot) and occupancy.is_free(cls, spot):
                occupancy.add(cls, spot)
                placements[cls.id] = spot
                waiting.remove(cls)

    unplaced = []
    for cls in waiting:
        if should_stop():
            unplaced.append(Unplaced(cls.id, STOPPED))
            continue
        spots = domains.spots(cls)
        free = [spot for spot in spots if occupancy.is_free(cls, spot)]
        if not free:
            unplaced.append(Unplaced(cls.id, why_taken(occupancy, cls, spots)))
            continue
        spot = rng.choice(free)
        occupancy.add(cls, spot)
        placements[cls.id] = spot
    return sorted(unplaced, key=lambda u: u.class_id)
