"""Moguća mesta časa: ono što ne zavisi od ostatka rasporeda.

Mesto je moguće ako je čas ceo u mreži termina, učionica odgovara času (kapacitet, tip,
oprema) i nijedno tvrdo ograničenje iz kataloga ga ne zabranjuje. Da li je mesto i slobodno
zavisi od ostalih časova, i to govore tabele zauzeća.
"""

from app.constraints import TYPES, basic
from app.scheduling.problem import ClassSpec, Problem, RoomSpec, Spot

NO_ROOM = "Nijedna učionica ne odgovara času po tipu, opremi i kapacitetu."
NO_TIME = "Tvrda ograničenja ne ostavljaju nijedan termin u kom čas staje u dan."
LOCKED_BREAKS_RULE = "Zaključani smeštaj krši tvrdo ograničenje."
LOCKED_OVERLAP = "Zaključani smeštaj se preklapa sa drugim zaključanim smeštajem."


class Domains:
    def __init__(self, problem: Problem):
        self.problem = problem
        self._hard_rules = []
        for name, kind in TYPES.items():
            own = [constraint for constraint in problem.constraints if constraint.type == name and constraint.is_hard]
            if own and kind.placement_rule:
                self._hard_rules.append(kind.placement_rule(own))
        self._spots: dict[int, list[Spot]] = {}

    def rooms(self, cls: ClassSpec) -> list[RoomSpec]:
        """Učionice koje odgovaraju času."""
        return [room for room in self.problem.rooms if not basic.room_findings(cls, room)]

    def allows(self, cls: ClassSpec, spot: Spot) -> bool:
        """Da li je mesto moguće za čas, bez obzira na ostale časove."""
        if not self.problem.fits_grid(cls, spot):
            return False
        room = self.problem.room_by_id.get(spot.room_id)
        if room is None or basic.room_findings(cls, room):
            return False
        return not any(finding.is_hard for rule in self._hard_rules for finding in rule(cls, spot))

    def spots(self, cls: ClassSpec) -> list[Spot]:
        """Sva moguća mesta časa, po danu, početnom slotu i učionici."""
        if cls.id not in self._spots:
            rooms = self.rooms(cls)
            found = []
            for day in self.problem.days:
                for start in range(self.problem.slots_per_day - cls.duration + 1):
                    for room in rooms:
                        spot = Spot(day, start, room.id)
                        if not any(finding.is_hard for rule in self._hard_rules for finding in rule(cls, spot)):
                            found.append(spot)
            self._spots[cls.id] = found
        return self._spots[cls.id]

    def why_empty(self, cls: ClassSpec) -> str:
        """Zašto čas nema nijedno moguće mesto."""
        return NO_TIME if self.rooms(cls) else NO_ROOM
