"""Evaluator: za raspored nalazi prekršena pravila i računa ocenu.

Manja ocena je bolja, a nula znači da nijedno meko ograničenje nije prekršeno. Tvrdi prekršaji
se ne sabiraju u ocenu, nego se broje posebno. Jezgro radi nad običnim podacima, istim koje
prima generator, a `evaluate` ih čita iz baze.
"""

from collections.abc import Mapping
from dataclasses import dataclass

from sqlalchemy.orm import Session

from app.constraints import TYPES, basic
from app.constraints.catalog import Finding, Violation
from app.models import ScheduleVersion
from app.scheduling.loading import load_placements, load_problem, spot_of
from app.scheduling.occupancy import Occupancy
from app.scheduling.problem import Problem, Schedule


@dataclass(frozen=True)
class Evaluation:
    violations: list[Violation]

    @property
    def score(self) -> int:
        return sum(violation.penalty for violation in self.violations)

    @property
    def hard_violations(self) -> int:
        return sum(1 for violation in self.violations if violation.is_hard)


def evaluate_schedule(
    problem: Problem, schedule: Schedule, placement_ids: Mapping[int, int] | None = None
) -> Evaluation:
    """Prekršaji rasporeda: osnovna pravila, pa tipovi iz kataloga, čas po čas redom iz rasporeda.

    `placement_ids` je identifikator smeštaja po času, kad raspored potiče iz baze.
    """
    occupancy = Occupancy(problem)
    for class_id, spot in schedule.items():
        occupancy.add(problem.class_by_id[class_id], spot)

    rules = []
    for name, kind in TYPES.items():
        own = [constraint for constraint in problem.constraints if constraint.type == name]
        if own:
            rules.append((kind.placement_rule(own), kind.reasons))

    violations = []
    for class_id, spot in schedule.items():
        cls = problem.class_by_id[class_id]
        found: list[tuple[Finding, str]] = [
            (finding, basic.REASONS[finding.kind]) for finding in basic.findings(problem, occupancy, cls, spot)
        ]
        for rule, reasons in rules:
            found.extend((finding, reasons.get(finding.kind, "")) for finding in rule(cls, spot))
        violations.extend(
            Violation(
                constraint_id=finding.constraint_id,
                placement_id=None if placement_ids is None else placement_ids.get(class_id),
                class_session_id=class_id,
                teacher_id=cls.teacher_id,
                kind=finding.kind,
                is_hard=finding.is_hard,
                priority=finding.priority,
                slots=finding.slots,
                penalty=finding.penalty,
                reason=reason,
            )
            for finding, reason in found
        )
    return Evaluation(violations)


def evaluate(session: Session, version: ScheduleVersion) -> Evaluation:
    problem = load_problem(session, version.semester)
    placements = load_placements(session, version)
    schedule = {placement.class_session_id: spot_of(placement) for placement in placements}
    return evaluate_schedule(problem, schedule, {placement.class_session_id: placement.id for placement in placements})
