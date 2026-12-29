"""Popravka konflikata: čas u konfliktu se premešta na mesto sa najmanje konflikata.

Ovo je poznata heuristika najmanjih konflikata. Zaključani časovi se ne pomeraju, pa se
pomera onaj koji je sa njima u konfliktu.
"""

import random

from app.generator.domain import Domains
from app.generator.local.budget import Budget
from app.generator.local.state import State
from app.scheduling.problem import ClassSpec, Spot

# Koliko često čas ide na slučajno mesto umesto na najbolje, da pretraga ne kruži.
RANDOM_WALK = 0.05


def best_spot(
    state: State, domains: Domains, cls: ClassSpec, rng: random.Random, avoid: Spot | None = None
) -> Spot:
    """Moguće mesto sa najmanje konflikata. Među jednakima bira slučajno, a mesto `avoid` samo ako nema drugog."""
    best: list[Spot] = []
    fewest = None
    for spot in domains.spots(cls):
        if spot == avoid:
            continue
        clashes = state.clashes(cls, spot)
        if fewest is None or clashes < fewest:
            best, fewest = [spot], clashes
        elif clashes == fewest:
            best.append(spot)
    return rng.choice(best) if best else avoid


def movable(state: State) -> list[int]:
    """Časovi u konfliktu koji smeju da se pomere, po identifikatoru."""
    return sorted(class_id for class_id in state.conflicted if class_id not in state.problem.locked)


def repair(
    state: State, domains: Domains, rng: random.Random, budget: Budget, share: float = 1.0, steps: int | None = None
) -> None:
    """Premešta časove u konfliktu dok konflikata ima i dok ne potroši svoj deo vremena i koraka.

    `steps` je najveći broj koraka u ovom pozivu.
    """
    last = None if steps is None else budget.steps + steps
    while True:
        waiting = movable(state)
        if not waiting or budget.spent(share) or (last is not None and budget.steps >= last):
            return
        budget.steps += 1
        cls = state.problem.class_by_id[rng.choice(waiting)]
        left = state.remove(cls)
        spots = domains.spots(cls)
        if len(spots) > 1 and rng.random() < RANDOM_WALK:
            spot = rng.choice(spots)
        else:
            spot = best_spot(state, domains, cls, rng, avoid=left)
        state.place(cls, spot)


def drop_conflicts(state: State) -> list[ClassSpec]:
    """Skida časove dok raspored ne ostane bez konflikata. Uvek skida onaj koji se preklapa u najviše slotova.

    Najmanji mogući skup je težak problem, pa je ovo pohlepna procena. Zaključani časovi ostaju.
    """
    dropped = []
    while True:
        waiting = movable(state)
        if not waiting:
            return dropped
        worst = max(waiting, key=lambda class_id: (sum(_overlaps(state, class_id)), -class_id))
        cls = state.problem.class_by_id[worst]
        state.remove(cls)
        dropped.append(cls)


def _overlaps(state: State, class_id: int) -> tuple[int, int, int]:
    return state.occupancy.overlaps(state.problem.class_by_id[class_id], state.placements[class_id])


# Koliko koraka popravke dobija jedan skinut čas da se vrati u raspored.
RETURN_STEPS = 100


def settle(
    state: State, domains: Domains, rng: random.Random, budget: Budget, share: float = 1.0
) -> list[ClassSpec]:
    """Ostavlja raspored bez konflikata i vraća časove koji su zato morali da izađu iz njega.

    Posle skidanja se svaki skinut čas još jednom vraća, uz kratku popravku. Ako popravka
    ne uspe, raspored se vraća na stanje pre pokušaja, pa pokušaj ne može da ga pokvari.
    """
    dropped = drop_conflicts(state)
    out = []
    for cls in sorted(dropped, key=lambda cls: cls.id):
        free = next((spot for spot in domains.spots(cls) if state.is_free(cls, spot)), None)
        if free is not None:
            state.place(cls, free)
            continue
        if budget.spent(share):
            out.append(cls)
            continue
        before = dict(state.placements)
        state.place(cls, best_spot(state, domains, cls, rng))
        repair(state, domains, rng, budget, share=share, steps=RETURN_STEPS)
        if state.conflicted:
            state.reset(before)
            out.append(cls)
    return out
