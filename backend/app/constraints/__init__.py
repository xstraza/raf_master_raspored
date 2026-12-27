"""Katalog tipova ograničenja. Nov tip se dodaje ovde, bez izmene šeme baze."""

from collections.abc import Iterable

from sqlalchemy.orm import Session

from app.constraints import general, time_window
from app.constraints.catalog import ConstraintType, InvalidConstraint
from app.models import Constraint, Semester
from app.scheduling.problem import ConstraintSpec

TYPES: dict[str, ConstraintType] = {kind.name: kind for kind in (time_window.TYPE, *general.TYPES)}

__all__ = ["TYPES", "ConstraintType", "InvalidConstraint", "new_constraint", "with_defaults"]


def new_constraint(
    session: Session, semester: Semester, type: str, parameters: dict, weight: int = 1, is_hard: bool = False
) -> Constraint:
    """Primerak ograničenja koji je njegov tip proverio. Diže InvalidConstraint ako nije ispravan."""
    kind = TYPES.get(type)
    if kind is None:
        raise InvalidConstraint(f"Tip ograničenja „{type}” ne postoji.")
    checked = kind.check(session, semester, parameters, weight, is_hard)
    return Constraint(semester=semester, type=type, parameters=checked, weight=weight, is_hard=is_hard)


def with_defaults(constraints: Iterable[ConstraintSpec]) -> tuple[ConstraintSpec, ...]:
    """Primerci semestra i, za svako pravilo za ceo raspored koje nema primerak, njegov početni oblik."""
    own = tuple(constraints)
    entered = {constraint.type for constraint in own}
    defaults = tuple(
        ConstraintSpec(id=None, type=kind.name, parameters=dict(kind.default_parameters), weight=kind.default_weight)
        for kind in TYPES.values()
        if kind.is_general and kind.name not in entered
    )
    return own + defaults
