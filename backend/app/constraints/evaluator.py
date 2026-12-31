"""Evaluator: za raspored nalazi prekršena pravila i računa ocenu.

Manja ocena je bolja, a nula znači da nijedno meko ograničenje nije prekršeno. Tvrdi prekršaji
se ne sabiraju u ocenu, nego se broje posebno. Jezgro radi nad običnim podacima, istim koje
prima generator, a `evaluate` ih čita iz baze.
"""

from collections.abc import Mapping
from dataclasses import dataclass

from sqlalchemy.orm import Session

from app.constraints import TYPES, basic
from app.constraints.catalog import GROUP, TEACHER, Finding, Violation
from app.models import ScheduleVersion
from app.scheduling.loading import load_placements, load_problem, spot_of
from app.scheduling.occupancy import Occupancy
from app.scheduling.problem import Problem, Schedule, course_pairs


@dataclass(frozen=True)
class RuleScore:
    """Zbir prekršaja jedne vrste u rasporedu."""

    kind: str
    is_hard: bool
    # Koliko puta je pravilo prekršeno.
    violations: int
    # Koliko jedinica pravilo broji: slotova, dana ili parova grupe i predmeta.
    units: int
    penalty: int


@dataclass(frozen=True)
class Evaluation:
    violations: list[Violation]

    def by_rule(self) -> list[RuleScore]:
        """Ocena razložena po vrsti prekršaja: prvo tvrdi, pa meki od najveće kazne."""
        totals: dict[tuple[str, bool], list[int]] = {}
        for violation in self.violations:
            total = totals.setdefault((violation.kind, violation.is_hard), [0, 0, 0])
            total[0] += 1
            total[1] += violation.slots
            total[2] += violation.penalty
        rows = [RuleScore(kind, is_hard, *total) for (kind, is_hard), total in totals.items()]
        return sorted(rows, key=lambda row: (not row.is_hard, -row.penalty, row.kind))

    @property
    def score(self) -> int:
        return sum(violation.penalty for violation in self.violations)

    @property
    def hard_violations(self) -> int:
        return sum(1 for violation in self.violations if violation.is_hard)


def soft_kinds(problem: Problem) -> set[str]:
    """Vrste prekršaja koje meka pravila u problemu broje, i kad raspored nijedno ne krši."""
    kinds: set[str] = set()
    for constraint in problem.constraints:
        if constraint.is_hard or constraint.type not in TYPES:
            continue
        reasons = TYPES[constraint.type].reasons
        # Vremenski prozor broji samo svoju vrstu, a ostala pravila sve svoje vrste.
        own = constraint.parameters.get("kind")
        kinds.update([own] if own in reasons else reasons)
    return kinds


def evaluate_schedule(
    problem: Problem, schedule: Schedule, placement_ids: Mapping[int, int] | None = None
) -> Evaluation:
    """Prekršaji rasporeda: prvo pravila nad smeštajem, čas po čas redom iz rasporeda, pa nad danom i parom.

    `placement_ids` je identifikator smeštaja po času, kad raspored potiče iz baze.
    """
    occupancy = Occupancy(problem)
    for class_id, spot in schedule.items():
        occupancy.add(problem.class_by_id[class_id], spot)

    placement_rules, day_rules, pair_rules = [], [], []
    for name, kind in TYPES.items():
        own = [constraint for constraint in problem.constraints if constraint.type == name]
        if not own:
            continue
        if kind.placement_rule:
            placement_rules.append((kind.placement_rule(own), kind.reasons))
        if kind.day_rule:
            day_rules.append((kind.day_rule(own), kind.reasons))
        if kind.pair_rule:
            pair_rules.append((kind.pair_rule(own), kind.reasons))

    def violation(finding: Finding, reason: str, **where) -> Violation:
        return Violation(
            constraint_id=finding.constraint_id,
            kind=finding.kind,
            is_hard=finding.is_hard,
            priority=finding.priority,
            slots=finding.slots,
            penalty=finding.penalty,
            reason=reason,
            **where,
        )

    violations = []
    for class_id, spot in schedule.items():
        cls = problem.class_by_id[class_id]
        where = {
            "placement_id": None if placement_ids is None else placement_ids.get(class_id),
            "class_session_id": class_id,
            "teacher_id": cls.teacher_id,
        }
        for finding in basic.findings(problem, occupancy, cls, spot):
            violations.append(violation(finding, basic.REASONS[finding.kind], **where))
        for rule, reasons in placement_rules:
            violations.extend(violation(finding, reasons.get(finding.kind, ""), **where) for finding in rule(cls, spot))

    # Pravila nad danom: svaki nastavnik i svaka grupa, dan po dan.
    for subject, table, key in ((TEACHER, occupancy.teachers, "teacher_id"), (GROUP, occupancy.groups, "group_id")):
        for subject_id in sorted(table):
            for day in problem.days:
                occupied = occupancy.day_mask(table[subject_id], day)
                if not occupied:
                    continue
                for rule, reasons in day_rules:
                    violations.extend(
                        violation(finding, reasons.get(finding.kind, ""), day=day, **{key: subject_id})
                        for finding in rule(subject, occupied)
                    )

    # Pravila nad parom grupe i predmeta.
    for (group_id, course_id), (lectures, exercises) in sorted(course_pairs(problem, schedule).items()):
        for rule, reasons in pair_rules:
            violations.extend(
                violation(finding, reasons.get(finding.kind, ""), group_id=group_id, course_id=course_id)
                for finding in rule(lectures, exercises)
            )
    return Evaluation(violations)


def evaluate(session: Session, version: ScheduleVersion) -> Evaluation:
    problem = load_problem(session, version.semester)
    placements = load_placements(session, version)
    schedule = {placement.class_session_id: spot_of(placement) for placement in placements}
    return evaluate_schedule(problem, schedule, {placement.class_session_id: placement.id for placement in placements})
