"""Evaluator: za verziju rasporeda nalazi prekršena ograničenja i računa ocenu.

Manja ocena je bolja, a nula znači da nijedno meko ograničenje nije prekršeno. Tvrdi prekršaji
se ne sabiraju u ocenu, nego se broje posebno. Za sada pokriva tipove iz kataloga, a ugrađena
pravila o preklapanju i učionicama ostaju u proveri pomeranja.
"""

from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.constraints import TYPES
from app.constraints.catalog import Violation
from app.models import Constraint, Placement, ScheduleVersion


@dataclass(frozen=True)
class Evaluation:
    violations: list[Violation]

    @property
    def score(self) -> int:
        return sum(violation.penalty for violation in self.violations)

    @property
    def hard_violations(self) -> int:
        return sum(1 for violation in self.violations if violation.is_hard)


def evaluate(session: Session, version: ScheduleVersion) -> Evaluation:
    constraints = session.scalars(
        select(Constraint).where(Constraint.semester_id == version.semester_id).order_by(Constraint.id)
    ).all()
    placements = session.scalars(
        select(Placement)
        .where(Placement.schedule_version_id == version.id)
        .options(selectinload(Placement.class_session))
        .order_by(Placement.day, Placement.start_slot, Placement.id)
    ).all()

    violations = []
    for name, kind in TYPES.items():
        own = [constraint for constraint in constraints if constraint.type == name]
        if own:
            violations.extend(kind.evaluate(own, list(placements)))
    return Evaluation(violations)
