"""Vremenski prozor: ćelije mreže termina u kojima subjekat ne može, radije ne bi ili želi nastavu.

Subjekat je za sada samo nastavnik. Nastavnik u semestru ima najviše tri primerka, po jedan
za svaku vrstu prozora. Primerak „ne može” postoji čim je za nastavnika išta uneto, makar i
bez ćelija, i nosi belešku, oznaku „bez ograničenja” i oznaku da je unos preuzet a nije potvrđen.
"""

import enum
from collections.abc import Sequence
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.constraints.catalog import (
    TEACHER,
    ConstraintType,
    Finding,
    InvalidConstraint,
    PlacementRule,
    penalty_per_slot,
)
from app.models import Constraint, Semester, Teacher
from app.scheduling.problem import ClassSpec, ConstraintSpec, Spot

NAME = "time_window"
NOTE_LENGTH = 2000
PRIORITIES = range(1, 6)
DEFAULT_PRIORITY = 3

# Ćelija mreže: dan (0 je ponedeljak) i slot (0 je prvi u danu), kao kod smeštaja.
Cell = tuple[int, int]


class Kind(enum.StrEnum):
    UNAVAILABLE = "unavailable"  # ne može, tvrdo
    AVOID = "avoid"  # radije ne, meko
    PREFER = "prefer"  # želi, meko


class Parameters(BaseModel):
    model_config = ConfigDict(extra="forbid")

    subject: Literal["teacher"]
    subject_id: int
    kind: Kind
    cells: list[Cell]
    note: str = Field(default="", max_length=NOTE_LENGTH)
    no_restrictions: bool = False
    # Unos je preuzet iz drugog semestra i administrator ga još nije potvrdio.
    unconfirmed: bool = False


def check(session: Session, semester: Semester, parameters: dict, weight: int, is_hard: bool) -> dict:
    try:
        data = Parameters.model_validate(parameters)
    except ValidationError as error:
        raise InvalidConstraint("Parametri vremenskog prozora nisu ispravni.") from error

    if session.get(Teacher, data.subject_id) is None:
        raise InvalidConstraint("Nastavnik ne postoji.")
    if any(day not in semester.days or not 0 <= slot < semester.slots_per_day for day, slot in data.cells):
        raise InvalidConstraint("Ćelija je van mreže termina semestra.")
    if len(set(data.cells)) != len(data.cells):
        raise InvalidConstraint("Ista ćelija je navedena dva puta.")
    if is_hard != (data.kind is Kind.UNAVAILABLE):
        raise InvalidConstraint("Tvrd je samo prozor „ne može”, a ostali su meki.")
    if not is_hard and weight not in PRIORITIES:
        raise InvalidConstraint("Prioritet je od 1 do 5.")
    if data.no_restrictions and data.cells:
        raise InvalidConstraint("Nastavnik bez ograničenja nema označene ćelije.")

    return {**data.model_dump(mode="json"), "cells": [list(cell) for cell in sorted(data.cells)]}


REASONS = {
    Kind.UNAVAILABLE.value: "Nastavnik u ovom terminu ne može.",
    Kind.AVOID.value: "Nastavnik u ovom terminu radije ne bi.",
    Kind.PREFER.value: "Termin je van željenih termina nastavnika.",
}


def placement_rule(constraints: Sequence[ConstraintSpec]) -> PlacementRule:
    """Svaki slot časa se ocenjuje prema ćeliji nastavnika u koju pada.

    „Ne može” je tvrd prekršaj, a „radije ne” košta prioritet tog prozora. Kad nastavnik ima
    ćelije „želi”, slot u slobodnoj ćeliji košta prioritet prozora „želi”. Gleda se nastavnik
    koji čas drži, a to ne mora da bude nastavnik iz raspodele.
    """
    windows: dict[int, dict[Kind, tuple[ConstraintSpec, frozenset[Cell]]]] = {}
    for constraint in constraints:
        if constraint.parameters["subject"] == TEACHER:
            cells = frozenset(tuple(cell) for cell in constraint.parameters["cells"])
            windows.setdefault(constraint.parameters["subject_id"], {})[Kind(constraint.parameters["kind"])] = (
                constraint,
                cells,
            )
    # Slot van svih prozora krši „želi”, ako ga nastavnik ima.
    marked = {subject_id: frozenset().union(*(cells for _, cells in own.values())) for subject_id, own in windows.items()}
    empty: frozenset[Cell] = frozenset()

    def rule(cls: ClassSpec, spot: Spot) -> list[Finding]:
        own = windows.get(cls.teacher_id)
        if not own:
            return []
        taken = [(spot.day, spot.start_slot + offset) for offset in range(cls.duration)]
        found = []
        for kind in Kind:
            if kind not in own:
                continue
            constraint, cells = own[kind]
            if kind is Kind.PREFER:
                slots = sum(1 for cell in taken if cell not in marked[cls.teacher_id]) if cells else 0
            else:
                slots = sum(1 for cell in taken if cell in (cells or empty))
            if slots:
                found.append(
                    Finding(
                        kind=kind.value,
                        is_hard=constraint.is_hard,
                        slots=slots,
                        penalty=0 if constraint.is_hard else slots * penalty_per_slot(constraint.weight),
                        constraint_id=constraint.id,
                        priority=None if constraint.is_hard else constraint.weight,
                    )
                )
        return found

    return rule


TYPE = ConstraintType(name=NAME, label="Vremenski prozor", check=check, placement_rule=placement_rule, reasons=REASONS)


def _of_teacher(teacher_id: int):
    return (
        Constraint.type == NAME,
        Constraint.parameters["subject"].as_string() == TEACHER,
        Constraint.parameters["subject_id"].as_integer() == teacher_id,
    )


def teacher_windows(session: Session, semester_id: int, teacher_id: int) -> dict[Kind, Constraint]:
    """Prozori nastavnika u semestru, po vrsti."""
    rows = session.scalars(
        select(Constraint).where(Constraint.semester_id == semester_id, *_of_teacher(teacher_id))
    ).all()
    return {Kind(row.parameters["kind"]): row for row in rows}


def delete_teacher_windows(session: Session, teacher_id: int, semester_id: int | None = None) -> None:
    """Briše prozore nastavnika u jednom semestru, ili u svim kad semestar nije zadat."""
    query = delete(Constraint).where(*_of_teacher(teacher_id))
    if semester_id is not None:
        query = query.where(Constraint.semester_id == semester_id)
    session.execute(query.execution_options(synchronize_session=False))
