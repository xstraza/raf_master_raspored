"""Lažni generator: svaki čas stavlja na prvo slobodno moguće mesto i ne gleda meka ograničenja.

Služi da se ostatak sistema napravi i testira pre pravog generatora.
"""

from app.generator.contract import ShouldStop, Solution, SolveSettings, Status, Unplaced, never_stop
from app.generator.domain import LOCKED_BREAKS_RULE, LOCKED_OVERLAP, Domains
from app.scheduling.occupancy import Occupancy
from app.scheduling.problem import Problem

NO_FREE_SPOT = "Nema termina u kom su slobodni nastavnik, sve grupe i odgovarajuća učionica."
STOPPED = "Generisanje je prekinuto pre nego što je čas došao na red."


def place_locked(problem: Problem, domains: Domains, occupancy: Occupancy) -> list[Unplaced]:
    """Stavlja zaključane smeštaje u tabele zauzeća. Vraća one koji ne mogu da ostanu gde su."""
    broken = []
    for class_id, spot in sorted(problem.locked.items()):
        cls = problem.class_by_id[class_id]
        if not domains.allows(cls, spot):
            broken.append(Unplaced(class_id, LOCKED_BREAKS_RULE))
        elif not occupancy.is_free(cls, spot):
            broken.append(Unplaced(class_id, LOCKED_OVERLAP))
        else:
            occupancy.add(cls, spot)
    return broken


def solve(problem: Problem, settings: SolveSettings, should_stop: ShouldStop = never_stop) -> Solution:
    domains = Domains(problem)
    occupancy = Occupancy(problem)
    broken = place_locked(problem, domains, occupancy)
    if broken:
        return Solution(placements={}, unplaced=broken, status=Status.UNSOLVABLE)

    placements = dict(problem.locked)
    unplaced = []
    unsolvable = False
    for cls in sorted(problem.classes, key=lambda cls: cls.id):
        if cls.id in placements:
            continue
        if should_stop():
            unplaced.append(Unplaced(cls.id, STOPPED))
            continue
        spots = domains.spots(cls)
        spot = next((spot for spot in spots if occupancy.is_free(cls, spot)), None)
        if spot is None:
            unsolvable = unsolvable or not spots
            unplaced.append(Unplaced(cls.id, NO_FREE_SPOT if spots else domains.why_empty(cls)))
            continue
        occupancy.add(cls, spot)
        placements[cls.id] = spot

    status = Status.UNSOLVABLE if unsolvable else Status.PARTIAL if unplaced else Status.COMPLETE
    return Solution(placements=placements, unplaced=unplaced, status=status)
