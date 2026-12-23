"""Vremenski prozor: ćelije mreže termina u kojima subjekat ne može, radije ne bi ili želi nastavu.

Subjekat je za sada samo nastavnik. Nastavnik u semestru ima najviše tri primerka, po jedan
za svaku vrstu prozora. Primerak „ne može” postoji čim je za nastavnika išta uneto, makar i
bez ćelija, i nosi belešku, oznaku „bez ograničenja” i oznaku da je unos preuzet a nije potvrđen.
"""

import enum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.constraints.catalog import ConstraintType, InvalidConstraint, Violation, penalty_per_slot
from app.models import Constraint, Placement, Semester, Teacher

NAME = "time_window"
TEACHER = "teacher"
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


def evaluate(constraints: list[Constraint], placements: list[Placement]) -> list[Violation]:
    """Svaki slot časa se ocenjuje prema ćeliji nastavnika u koju pada.

    „Ne može” je tvrd prekršaj, a „radije ne” košta prioritet tog prozora. Kad nastavnik ima
    ćelije „želi”, slot u slobodnoj ćeliji košta prioritet prozora „želi”. Gleda se nastavnik
    koji čas drži, a to ne mora da bude nastavnik iz raspodele.
    """
    windows: dict[int, dict[Kind, Constraint]] = {}
    for constraint in constraints:
        if constraint.parameters["subject"] == TEACHER:
            windows.setdefault(constraint.parameters["subject_id"], {})[Kind(constraint.parameters["kind"])] = constraint

    found = []
    for placement in placements:
        class_session = placement.class_session
        own = windows.get(class_session.teacher_id)
        if not own:
            continue
        cells = {kind: {tuple(cell) for cell in row.parameters["cells"]} for kind, row in own.items()}
        taken = [(placement.day, placement.start_slot + offset) for offset in range(class_session.duration_slots)]
        marked = set().union(*cells.values())
        # Slot van svih prozora krši „želi”, ako ga nastavnik ima.
        broken = {
            Kind.UNAVAILABLE: [cell for cell in taken if cell in cells.get(Kind.UNAVAILABLE, ())],
            Kind.AVOID: [cell for cell in taken if cell in cells.get(Kind.AVOID, ())],
            Kind.PREFER: [cell for cell in taken if cell not in marked] if cells.get(Kind.PREFER) else [],
        }
        for kind, slots in broken.items():
            if not slots:
                continue
            row = own[kind]
            found.append(
                Violation(
                    constraint_id=row.id,
                    placement_id=placement.id,
                    class_session_id=class_session.id,
                    teacher_id=class_session.teacher_id,
                    kind=kind.value,
                    is_hard=row.is_hard,
                    priority=None if row.is_hard else row.weight,
                    slots=len(slots),
                    penalty=0 if row.is_hard else len(slots) * penalty_per_slot(row.weight),
                )
            )
    return found


TYPE = ConstraintType(name=NAME, label="Vremenski prozor", check=check, evaluate=evaluate)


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
