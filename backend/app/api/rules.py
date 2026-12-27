"""Pravila za ceo raspored: uključenost i težina po semestru."""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import audit
from app.api.errors import get_or_404
from app.api.schemas import RuleIn, RuleOut
from app.constraints import TYPES, ConstraintType, InvalidConstraint
from app.db import get_session
from app.models import Constraint, Semester

router = APIRouter(tags=["ograničenja"])

GENERAL = {name: kind for name, kind in TYPES.items() if kind.is_general}


def rule_out(kind: ConstraintType, row: Constraint | None) -> RuleOut:
    """Pravilo kakvo važi u semestru: uneto, ili u početnom obliku dok ga niko nije menjao."""
    parameters = {**kind.default_parameters, **(row.parameters if row else {})}
    return RuleOut(
        type=kind.name,
        label=kind.label,
        enabled=parameters.pop("enabled"),
        weight=row.weight if row else kind.default_weight,
        default_weight=kind.default_weight,
        parameters=parameters,
    )


def rows_of(session: Session, semester_id: int) -> dict[str, Constraint]:
    rows = session.scalars(
        select(Constraint).where(Constraint.semester_id == semester_id, Constraint.type.in_(GENERAL)).order_by(Constraint.id)
    )
    return {row.type: row for row in rows}


@router.get("/semesters/{semester_id}/rules", response_model=list[RuleOut])
def list_rules(semester_id: int, session: Session = Depends(get_session)):
    """Sva pravila za ceo raspored, redom iz kataloga."""
    get_or_404(session, Semester, semester_id, "Semestar ne postoji.")
    rows = rows_of(session, semester_id)
    return [rule_out(kind, rows.get(name)) for name, kind in GENERAL.items()]


@router.put("/semesters/{semester_id}/rules/{type}", response_model=RuleOut)
def set_rule(semester_id: int, type: str, data: RuleIn, session: Session = Depends(get_session)):
    """Uključuje ili isključuje pravilo i zadaje mu težinu i parametre."""
    semester = get_or_404(session, Semester, semester_id, "Semestar ne postoji.")
    kind = GENERAL.get(type)
    if kind is None:
        raise HTTPException(status_code=404, detail="Pravilo ne postoji.")
    row = rows_of(session, semester_id).get(type)
    before = rule_out(kind, row)

    try:
        parameters = kind.check(session, semester, {"enabled": data.enabled, **data.parameters}, data.weight, False)
    except InvalidConstraint as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    if row is None:
        row = Constraint(semester=semester, type=type, is_hard=False)
        session.add(row)
    row.parameters, row.weight = parameters, data.weight
    session.flush()

    after = rule_out(kind, row)
    changes = audit.difference(flat(before), flat(after))
    if changes:
        audit.record(session, "rule", row.id, "update", changes, subject=kind.label, semester=semester)
    session.commit()
    return after


def flat(rule: RuleOut) -> dict:
    return {"enabled": rule.enabled, "weight": rule.weight, **rule.parameters}
