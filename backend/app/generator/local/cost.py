"""Ocena mekih ograničenja koju generator vodi uz svaki potez.

Koristi iste funkcije kazne kao evaluator (odeljak 6 specifikacije). Kazna svakog dela rasporeda
se pamti: smeštaja, dana nastavnika ili grupe, i para grupe i predmeta. Potez menja samo delove
koje dotiče, pa se samo oni računaju ponovo. Raspored ovde nema preklapanja.
"""

from app.constraints import TYPES
from app.constraints.catalog import GROUP, TEACHER
from app.scheduling.occupancy import Occupancy
from app.scheduling.problem import EXERCISE, LECTURE, ClassSpec, Problem, Spot, week_slot

DayKey = tuple[str, int, int]
PairKey = tuple[int, int]


class Rules:
    """Funkcije kazne iz kataloga, sa zapamćenim ishodima."""

    def __init__(self, problem: Problem):
        self._placement_rules, self._day_rules, self._pair_rules = [], [], []
        for name, kind in TYPES.items():
            own = [constraint for constraint in problem.constraints if constraint.type == name]
            if not own:
                continue
            if kind.placement_rule:
                self._placement_rules.append(kind.placement_rule(own))
            if kind.day_rule:
                self._day_rules.append(kind.day_rule(own))
            if kind.pair_rule:
                self._pair_rules.append(kind.pair_rule(own))
        self._placement: dict[tuple[int, Spot], int] = {}
        self._day: dict[tuple[str, int], int] = {}

    def placement(self, cls: ClassSpec, spot: Spot) -> int:
        key = (cls.id, spot)
        cost = self._placement.get(key)
        if cost is None:
            cost = self._placement[key] = sum(
                finding.penalty for rule in self._placement_rules for finding in rule(cls, spot)
            )
        return cost

    def day(self, subject: str, occupied: int) -> int:
        key = (subject, occupied)
        cost = self._day.get(key)
        if cost is None:
            cost = self._day[key] = sum(finding.penalty for rule in self._day_rules for finding in rule(subject, occupied))
        return cost

    def pair(self, lectures: list[int], exercises: list[int]) -> int:
        return sum(finding.penalty for rule in self._pair_rules for finding in rule(lectures, exercises))


class SoftCost:
    """Zbir kazni mekih ograničenja za raspored u tabelama zauzeća, i kazna svakog dela posebno."""

    def __init__(self, problem: Problem, occupancy: Occupancy, placements: dict[int, Spot]):
        self.problem = problem
        self.occupancy = occupancy
        self.placements = placements
        self.rules = Rules(problem)
        self.days = tuple(problem.days)

        self.placement_cost: dict[int, int] = {}
        self.day_cost: dict[DayKey, int] = {}
        self.pair_cost: dict[PairKey, int] = {}
        # Časovi svakog para grupe i predmeta: da li je predavanje i gde počinje u nedelji.
        self.pairs: dict[PairKey, dict[int, tuple[bool, int]]] = {}

        for class_id, spot in placements.items():
            cls = problem.class_by_id[class_id]
            self.enter(cls, spot)
            self.placement_cost[class_id] = self.rules.placement(cls, spot)
        for subject, table in ((TEACHER, occupancy.teachers), (GROUP, occupancy.groups)):
            for subject_id in table:
                for day in self.days:
                    self.day_cost[(subject, subject_id, day)] = self.measure_day((subject, subject_id, day))
        for key in self.pairs:
            self.pair_cost[key] = self.measure_pair(key)
        self.total = sum(self.placement_cost.values()) + sum(self.day_cost.values()) + sum(self.pair_cost.values())

    def enter(self, cls: ClassSpec, spot: Spot) -> None:
        """Upisuje čas u parove grupe i predmeta."""
        if cls.course_id is None or cls.class_type not in (LECTURE, EXERCISE):
            return
        entry = (cls.class_type == LECTURE, week_slot(self.problem, spot))
        for group_id in cls.group_ids:
            self.pairs.setdefault((group_id, cls.course_id), {})[cls.id] = entry

    def day_keys(self, cls: ClassSpec, days: set[int]) -> list[DayKey]:
        """Dani nastavnika i grupa časa koje pomeranje između datih dana dotiče."""
        keys = [(TEACHER, cls.teacher_id, day) for day in days]
        keys.extend((GROUP, group_id, day) for group_id in cls.group_ids for day in days)
        return keys

    def pair_keys(self, cls: ClassSpec) -> list[PairKey]:
        if cls.course_id is None or cls.class_type not in (LECTURE, EXERCISE):
            return []
        return [(group_id, cls.course_id) for group_id in cls.group_ids]

    def measure_day(self, key: DayKey) -> int:
        subject, subject_id, day = key
        table = self.occupancy.teachers if subject == TEACHER else self.occupancy.groups
        row = table.get(subject_id)
        if row is None or day not in self.days:
            return 0
        occupied = self.occupancy.day_mask(row, day)
        return self.rules.day(subject, occupied) if occupied else 0

    def measure_pair(self, key: PairKey) -> int:
        lectures, exercises = [], []
        for is_lecture, start in self.pairs.get(key, {}).values():
            (lectures if is_lecture else exercises).append(start)
        return self.rules.pair(lectures, exercises)
