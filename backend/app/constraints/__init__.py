"""Katalog tipova ograničenja. Nov tip se dodaje ovde, bez izmene šeme baze."""

from sqlalchemy.orm import Session

from app.constraints import time_window
from app.constraints.catalog import ConstraintType, InvalidConstraint
from app.models import Constraint, Semester

TYPES: dict[str, ConstraintType] = {kind.name: kind for kind in (time_window.TYPE,)}

__all__ = ["TYPES", "ConstraintType", "InvalidConstraint", "new_constraint"]


def new_constraint(
    session: Session, semester: Semester, type: str, parameters: dict, weight: int = 1, is_hard: bool = False
) -> Constraint:
    """Primerak ograničenja koji je njegov tip proverio. Diže InvalidConstraint ako nije ispravan."""
    kind = TYPES.get(type)
    if kind is None:
        raise InvalidConstraint(f"Tip ograničenja „{type}” ne postoji.")
    checked = kind.check(session, semester, parameters, weight, is_hard)
    return Constraint(semester=semester, type=type, parameters=checked, weight=weight, is_hard=is_hard)
