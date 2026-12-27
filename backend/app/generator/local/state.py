"""Stanje pretrage: gde je koji čas, tabele zauzeća i skup časova u konfliktu.

Raspored u stanju sme da ima preklapanja. Skup časova u konfliktu se održava uz svaki
potez: proveravaju se samo časovi koji sa pomerenim dele nastavnika, grupu ili učionicu
u nekom slotu, a ne ceo raspored.
"""

from app.scheduling.occupancy import Occupancy
from app.scheduling.problem import ClassSpec, Problem, Spot

TEACHER, GROUP, ROOM = "t", "g", "r"


class State:
    def __init__(self, problem: Problem, occupancy: Occupancy | None = None):
        self.problem = problem
        self.occupancy = occupancy or Occupancy(problem)
        self.placements: dict[int, Spot] = {}
        # Časovi koji u bar jednom slotu dele nastavnika, grupu ili učionicu sa drugim časom.
        self.conflicted: set[int] = set()
        # Ko je u kojoj ćeliji nedelje, po resursu.
        self._who: dict[tuple[str, int], dict[int, set[int]]] = {}

    def _resources(self, cls: ClassSpec, spot: Spot) -> list[tuple[str, int]]:
        resources = [(TEACHER, cls.teacher_id), *((GROUP, group_id) for group_id in cls.group_ids)]
        if not self.problem.room_by_id[spot.room_id].is_online:
            resources.append((ROOM, spot.room_id))
        return resources

    def _neighbours(self, cls: ClassSpec, spot: Spot) -> set[int]:
        """Ostali časovi koji sa ovim dele neki resurs u nekom slotu."""
        found: set[int] = set()
        cells = self.occupancy.cells(cls, spot)
        for resource in self._resources(cls, spot):
            by_cell = self._who.get(resource)
            if by_cell:
                for cell in cells:
                    found |= by_cell.get(cell, ())
        found.discard(cls.id)
        return found

    def place(self, cls: ClassSpec, spot: Spot) -> None:
        """Stavlja čas na mesto, i kad to pravi konflikt."""
        self.occupancy.add(cls, spot)
        self.placements[cls.id] = spot
        cells = self.occupancy.cells(cls, spot)
        for resource in self._resources(cls, spot):
            by_cell = self._who.setdefault(resource, {})
            for cell in cells:
                by_cell.setdefault(cell, set()).add(cls.id)
        neighbours = self._neighbours(cls, spot)
        if neighbours:
            self.conflicted.add(cls.id)
            self.conflicted |= neighbours

    def remove(self, cls: ClassSpec) -> Spot:
        """Skida čas sa njegovog mesta i vraća to mesto."""
        spot = self.placements.pop(cls.id)
        neighbours = self._neighbours(cls, spot)
        cells = self.occupancy.cells(cls, spot)
        for resource in self._resources(cls, spot):
            by_cell = self._who[resource]
            for cell in cells:
                by_cell[cell].discard(cls.id)
        self.occupancy.remove(cls, spot)
        self.conflicted.discard(cls.id)
        # Sused ostaje u konfliktu samo ako se i dalje preklapa sa nekim drugim.
        for other_id in neighbours:
            other = self.problem.class_by_id[other_id]
            if not any(self.occupancy.overlaps(other, self.placements[other_id])):
                self.conflicted.discard(other_id)
        return spot

    def reset(self, placements: dict[int, Spot]) -> None:
        """Vraća stanje na dati raspored."""
        for class_id in list(self.placements):
            self.remove(self.problem.class_by_id[class_id])
        for class_id, spot in placements.items():
            self.place(self.problem.class_by_id[class_id], spot)

    def is_free(self, cls: ClassSpec, spot: Spot) -> bool:
        return self.occupancy.is_free(cls, spot)

    def clashes(self, cls: ClassSpec, spot: Spot) -> int:
        return self.occupancy.clashes(cls, spot)
