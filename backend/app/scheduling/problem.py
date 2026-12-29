"""Opis problema raspoređivanja u običnim podacima: mreža termina, učionice, časovi i ograničenja."""

from collections.abc import Mapping
from dataclasses import dataclass, field
from functools import cached_property
from typing import NamedTuple

# Čas u učionici ovog tipa ne zauzima učionicu, pa ih u istom slotu može biti više.
ONLINE = "online"


class Spot(NamedTuple):
    """Mesto časa u rasporedu: dan (0 je ponedeljak), početni slot (0 je prvi u danu) i učionica."""

    day: int
    start_slot: int
    room_id: int


@dataclass(frozen=True)
class RoomSpec:
    id: int
    capacity: int | None = None
    room_type: str | None = None
    equipment: frozenset[str] = frozenset()

    @property
    def is_online(self) -> bool:
        return self.room_type == ONLINE


@dataclass(frozen=True)
class ClassSpec:
    """Čas: jedinica koja se raspoređuje."""

    id: int
    teacher_id: int
    group_ids: tuple[int, ...]
    duration: int
    # Zbir veličina grupa. Prazno kad veličina neke grupe nije poznata.
    size: int | None = None
    required_room_type: str | None = None
    required_equipment: frozenset[str] = frozenset()
    course_id: int | None = None
    # "lecture" ili "exercise".
    class_type: str | None = None


@dataclass(frozen=True)
class ConstraintSpec:
    """Primerak ograničenja iz kataloga."""

    id: int | None
    type: str
    parameters: Mapping
    weight: int = 1
    is_hard: bool = False


@dataclass(frozen=True)
class Problem:
    days: tuple[int, ...]
    slots_per_day: int
    rooms: tuple[RoomSpec, ...]
    classes: tuple[ClassSpec, ...]
    constraints: tuple[ConstraintSpec, ...] = field(default=())
    # Zaključani smeštaji, po času. Generator ih ne sme da menja.
    locked: Mapping[int, "Spot"] = field(default_factory=dict)
    # Polazni smeštaji nezaključanih časova, za režim „doradi”.
    initial: Mapping[int, "Spot"] = field(default_factory=dict)

    @cached_property
    def room_by_id(self) -> dict[int, RoomSpec]:
        return {room.id: room for room in self.rooms}

    @cached_property
    def class_by_id(self) -> dict[int, ClassSpec]:
        return {cls.id: cls for cls in self.classes}

    def fits_grid(self, cls: ClassSpec, spot: Spot) -> bool:
        """Da li je čas ceo u mreži termina: u radnom danu i između prvog i poslednjeg slota."""
        return spot.day in self.days and spot.start_slot >= 0 and spot.start_slot + cls.duration <= self.slots_per_day


# Raspored: mesto svakog raspoređenog časa, po identifikatoru časa.
Schedule = Mapping[int, Spot]

LECTURE = "lecture"
EXERCISE = "exercise"


def week_slot(problem: Problem, spot: Spot) -> int:
    """Redni broj početnog slota u nedelji, od ponedeljka."""
    return spot.day * problem.slots_per_day + spot.start_slot


def course_pairs(problem: Problem, schedule: Schedule) -> dict[tuple[int, int], tuple[list[int], list[int]]]:
    """Za svaki par grupe i predmeta: počeci predavanja i počeci vežbi u nedelji."""
    pairs: dict[tuple[int, int], tuple[list[int], list[int]]] = {}
    for class_id, spot in schedule.items():
        cls = problem.class_by_id[class_id]
        if cls.course_id is None or cls.class_type not in (LECTURE, EXERCISE):
            continue
        for group_id in cls.group_ids:
            lectures, exercises = pairs.setdefault((group_id, cls.course_id), ([], []))
            (lectures if cls.class_type == LECTURE else exercises).append(week_slot(problem, spot))
    return pairs
