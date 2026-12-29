"""Sopstveni generator, lokalnom pretragom (odeljak 8 specifikacije).

Za sada radi prva dva koraka: proveru pre pretrage i početni raspored. Popravka konflikata
i poboljšanje mekih ograničenja dolaze posle.
"""

import random

from app.generator.contract import ShouldStop, Solution, SolveSettings, Status, Unplaced, never_stop
from app.generator.domain import Domains
from app.generator.fake import place_locked
from app.generator.local.construct import construct
from app.scheduling.occupancy import Occupancy
from app.scheduling.problem import Problem


def solve(problem: Problem, settings: SolveSettings, should_stop: ShouldStop = never_stop) -> Solution:
    domains = Domains(problem)
    occupancy = Occupancy(problem)

    # Provera pre pretrage: čas bez mogućeg mesta ili zaključani smeštaji u konfliktu prekidaju pokretanje.
    impossible = [Unplaced(cls.id, domains.why_empty(cls)) for cls in domains.empty() if cls.id not in problem.locked]
    impossible += place_locked(problem, domains, occupancy)
    if impossible:
        return Solution(placements={}, unplaced=sorted(impossible, key=lambda u: u.class_id), status=Status.UNSOLVABLE)

    placements = dict(problem.locked)
    unplaced = construct(problem, settings, domains, occupancy, placements, random.Random(settings.seed), should_stop)
    return Solution(placements=placements, unplaced=unplaced, status=Status.PARTIAL if unplaced else Status.COMPLETE)
