"""Poboljšanje: simulirano kaljenje nad rasporedom bez konflikata.

Potez je premeštanje jednog časa na drugo moguće mesto ili zamena mesta dva časa. Potez koji
bi napravio preklapanje se odbija, pa raspored ostaje ispravan. Potez koji pogoršava ocenu se
prihvata sa verovatnoćom koja opada kako pretraga odmiče. Ishod je najbolji raspored viđen
tokom pretrage, ne poslednji.
"""

import itertools
import math
import random

from app.generator.domain import Domains
from app.generator.local.budget import Budget
from app.generator.local.cost import SoftCost
from app.scheduling.occupancy import Occupancy
from app.scheduling.problem import Problem, Spot

# Temperatura na početku i na kraju. Na početku se pogoršanje od nekoliko poena često prihvata,
# a na kraju gotovo nikad.
START_TEMPERATURE = 3.0
END_TEMPERATURE = 0.05
# Udeo poteza koji su zamena mesta dva časa.
SWAP_SHARE = 0.25
# Na koliko koraka se proverava vreme i zahtev za prekid i računa temperatura.
CHECK_EVERY = 256


class Annealer:
    def __init__(self, problem: Problem, domains: Domains, placements: dict[int, Spot], rng: random.Random):
        self.problem = problem
        self.domains = domains
        self.rng = rng
        self.placements = dict(placements)
        self.occupancy = Occupancy(problem)
        for class_id, spot in self.placements.items():
            self.occupancy.add(problem.class_by_id[class_id], spot)
        self.cost = SoftCost(problem, self.occupancy, self.placements)
        self.movable = [
            problem.class_by_id[class_id] for class_id in sorted(self.placements) if class_id not in problem.locked
        ]
        self._allowed = {cls.id: set(domains.spots(cls)) for cls in self.movable}
        self.best = dict(self.placements)
        self.best_cost = self.cost.total
        self.accepted = 0

    def run(self, budget: Budget, start: float = START_TEMPERATURE, end: float = END_TEMPERATURE) -> None:
        if len(self.movable) < 1:
            return
        rng = self.rng
        began = budget.progress()
        temperature = start
        for step in itertools.count():
            if step % CHECK_EVERY == 0:
                if budget.spent():
                    return
                done = (budget.progress() - began) / (1 - began) if began < 1 else 1.0
                temperature = start * (end / start) ** done
            budget.steps += 1
            if rng.random() < SWAP_SHARE:
                self.swap(temperature)
            else:
                self.relocate(temperature)

    def accept(self, delta: int, temperature: float) -> bool:
        return delta <= 0 or self.rng.random() < math.exp(-delta / temperature)

    def relocate(self, temperature: float) -> None:
        """Premešta slučajno izabran čas na slučajno izabrano moguće mesto, ako je slobodno."""
        rng, cost, occupancy = self.rng, self.cost, self.occupancy
        cls = self.movable[int(rng.random() * len(self.movable))]
        spots = self.domains.spots(cls)
        new = spots[int(rng.random() * len(spots))]
        old = self.placements[cls.id]
        if new == old:
            return
        occupancy.remove(cls, old)
        if not occupancy.is_free(cls, new):
            occupancy.add(cls, old)
            return
        occupancy.add(cls, new)
        self.placements[cls.id] = new
        cost.enter(cls, new)

        day_keys = cost.day_keys(cls, {old.day, new.day})
        pair_keys = cost.pair_keys(cls)
        days = [cost.measure_day(key) for key in day_keys]
        pairs = [cost.measure_pair(key) for key in pair_keys]
        placed = cost.rules.placement(cls, new)
        delta = (
            placed
            - cost.placement_cost[cls.id]
            + sum(days)
            - sum(cost.day_cost[key] for key in day_keys)
            + sum(pairs)
            - sum(cost.pair_cost[key] for key in pair_keys)
        )
        if self.accept(delta, temperature):
            cost.placement_cost[cls.id] = placed
            for key, value in zip(day_keys, days):
                cost.day_cost[key] = value
            for key, value in zip(pair_keys, pairs):
                cost.pair_cost[key] = value
            self.moved(delta)
        else:
            occupancy.remove(cls, new)
            occupancy.add(cls, old)
            self.placements[cls.id] = old
            cost.enter(cls, old)

    def swap(self, temperature: float) -> None:
        """Dva slučajno izabrana časa menjaju mesta, ako je svakom mesto onog drugog moguće i slobodno."""
        rng, cost, occupancy = self.rng, self.cost, self.occupancy
        if len(self.movable) < 2:
            return
        first = self.movable[int(rng.random() * len(self.movable))]
        second = self.movable[int(rng.random() * len(self.movable))]
        if first is second:
            return
        a, b = self.placements[first.id], self.placements[second.id]
        if a == b or b not in self._allowed[first.id] or a not in self._allowed[second.id]:
            return
        occupancy.remove(first, a)
        occupancy.remove(second, b)
        if not occupancy.is_free(first, b):
            occupancy.add(first, a)
            occupancy.add(second, b)
            return
        occupancy.add(first, b)
        if not occupancy.is_free(second, a):
            occupancy.remove(first, b)
            occupancy.add(first, a)
            occupancy.add(second, b)
            return
        occupancy.add(second, a)
        self.placements[first.id], self.placements[second.id] = b, a
        cost.enter(first, b)
        cost.enter(second, a)

        touched = {a.day, b.day}
        day_keys = list(dict.fromkeys(cost.day_keys(first, touched) + cost.day_keys(second, touched)))
        pair_keys = list(dict.fromkeys(cost.pair_keys(first) + cost.pair_keys(second)))
        days = [cost.measure_day(key) for key in day_keys]
        pairs = [cost.measure_pair(key) for key in pair_keys]
        placed_first, placed_second = cost.rules.placement(first, b), cost.rules.placement(second, a)
        delta = (
            placed_first
            + placed_second
            - cost.placement_cost[first.id]
            - cost.placement_cost[second.id]
            + sum(days)
            - sum(cost.day_cost[key] for key in day_keys)
            + sum(pairs)
            - sum(cost.pair_cost[key] for key in pair_keys)
        )
        if self.accept(delta, temperature):
            cost.placement_cost[first.id], cost.placement_cost[second.id] = placed_first, placed_second
            for key, value in zip(day_keys, days):
                cost.day_cost[key] = value
            for key, value in zip(pair_keys, pairs):
                cost.pair_cost[key] = value
            self.moved(delta)
        else:
            occupancy.remove(first, b)
            occupancy.remove(second, a)
            occupancy.add(first, a)
            occupancy.add(second, b)
            self.placements[first.id], self.placements[second.id] = a, b
            cost.enter(first, a)
            cost.enter(second, b)

    def moved(self, delta: int) -> None:
        self.accepted += 1
        self.cost.total += delta
        if self.cost.total < self.best_cost:
            self.best_cost = self.cost.total
            self.best = dict(self.placements)
