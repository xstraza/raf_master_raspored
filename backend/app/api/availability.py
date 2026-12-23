"""Ograničenja semestra i dostupnost nastavnika: mreža vremenskih prozora jednog nastavnika."""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.api.errors import get_or_404
from app.api.schemas import (
    AvailabilityClass,
    AvailabilityFinding,
    AvailabilityIn,
    AvailabilityOut,
    AvailabilityOverviewOut,
    ConstraintOut,
    EvaluationOut,
    TeacherScoreOut,
    ViolationOut,
    TeacherAvailabilityOut,
    TeacherRef,
)
from app.constraints import InvalidConstraint, feasibility, new_constraint, time_window
from app.constraints.evaluator import evaluate
from app.constraints.time_window import DEFAULT_PRIORITY, Kind
from app.db import get_session
from app.models import Allocation, ChangeLog, ClassSession, Constraint, ScheduleVersion, Semester, Teacher

router = APIRouter(tags=["ograničenja"])


def availability_out(teacher_id: int, windows: dict[Kind, Constraint]) -> AvailabilityOut:
    def cells(kind: Kind) -> list:
        return windows[kind].parameters["cells"] if kind in windows else []

    def priority(kind: Kind) -> int:
        return windows[kind].weight if kind in windows else DEFAULT_PRIORITY

    entry = windows[Kind.UNAVAILABLE].parameters if Kind.UNAVAILABLE in windows else {}
    return AvailabilityOut(
        teacher_id=teacher_id,
        entered=bool(windows),
        unavailable=cells(Kind.UNAVAILABLE),
        avoid=cells(Kind.AVOID),
        prefer=cells(Kind.PREFER),
        avoid_priority=priority(Kind.AVOID),
        prefer_priority=priority(Kind.PREFER),
        note=entry.get("note", ""),
        no_restrictions=entry.get("no_restrictions", False),
    )


def summary(availability: AvailabilityOut) -> dict:
    """Za evidenciju izmena: koliko ćelija ima svako stanje."""
    return {
        "unavailable": len(availability.unavailable),
        "avoid": len(availability.avoid),
        "prefer": len(availability.prefer),
        "no_restrictions": availability.no_restrictions,
    }


@router.get("/semesters/{semester_id}/constraints", response_model=list[ConstraintOut])
def list_constraints(semester_id: int, session: Session = Depends(get_session)):
    """Svi primerci ograničenja semestra."""
    get_or_404(session, Semester, semester_id, "Semestar ne postoji.")
    return session.scalars(
        select(Constraint).where(Constraint.semester_id == semester_id).order_by(Constraint.id)
    ).all()


@router.get("/semesters/{semester_id}/availability", response_model=AvailabilityOverviewOut)
def availability_overview(semester_id: int, session: Session = Depends(get_session)):
    """Dostupnost nastavnika koji u semestru imaju čas. Nastavnici sa greškom su prvi, pa oni sa upozorenjem."""
    semester = get_or_404(session, Semester, semester_id, "Semestar ne postoji.")
    class_sessions = session.scalars(
        select(ClassSession)
        .join(ClassSession.allocation)
        .where(Allocation.semester_id == semester_id)
        .options(selectinload(ClassSession.teacher), selectinload(ClassSession.allocation).selectinload(Allocation.course))
        .order_by(ClassSession.id)
    ).all()
    # Čas pripada onome ko ga drži, a to ne mora da bude nastavnik iz raspodele.
    classes: dict[Teacher, list[ClassSession]] = {}
    for class_session in class_sessions:
        classes.setdefault(class_session.teacher, []).append(class_session)

    windows: dict[int, dict[Kind, Constraint]] = {}
    for row in session.scalars(
        select(Constraint).where(Constraint.semester_id == semester_id, Constraint.type == time_window.NAME)
    ):
        windows.setdefault(row.parameters["subject_id"], {})[Kind(row.parameters["kind"])] = row

    teachers = []
    for teacher, own in classes.items():
        availability = availability_out(teacher.id, windows.get(teacher.id, {}))
        found = feasibility.findings(
            semester.days,
            semester.slots_per_day,
            {tuple(cell) for cell in availability.unavailable},
            {tuple(cell) for cell in availability.prefer},
            [class_session.duration_slots for class_session in own],
        )
        teachers.append(
            TeacherAvailabilityOut(
                teacher=TeacherRef.model_validate(teacher),
                load_slots=sum(class_session.duration_slots for class_session in own),
                classes=[
                    AvailabilityClass(
                        id=class_session.id,
                        course=class_session.allocation.course.name,
                        class_type=class_session.allocation.class_type,
                        duration_slots=class_session.duration_slots,
                    )
                    for class_session in own
                ],
                availability=availability,
                findings=[AvailabilityFinding(level=f.level, message=f.message) for f in found],
            )
        )

    def order(row: TeacherAvailabilityOut):
        levels = {finding.level for finding in row.findings}
        severity = 0 if feasibility.ERROR in levels else 1 if feasibility.WARNING in levels else 2
        return severity, row.teacher.last_name, row.teacher.first_name, row.teacher.id

    return AvailabilityOverviewOut(
        days=semester.days,
        first_slot_start=semester.first_slot_start,
        slots_per_day=semester.slots_per_day,
        slot_minutes=semester.slot_minutes,
        teachers=sorted(teachers, key=order),
    )


@router.get("/semesters/{semester_id}/teachers/{teacher_id}/availability", response_model=AvailabilityOut)
def get_availability(semester_id: int, teacher_id: int, session: Session = Depends(get_session)):
    get_or_404(session, Semester, semester_id, "Semestar ne postoji.")
    get_or_404(session, Teacher, teacher_id, "Nastavnik ne postoji.")
    return availability_out(teacher_id, time_window.teacher_windows(session, semester_id, teacher_id))


@router.put("/semesters/{semester_id}/teachers/{teacher_id}/availability", response_model=AvailabilityOut)
def set_availability(
    semester_id: int, teacher_id: int, data: AvailabilityIn, session: Session = Depends(get_session)
):
    """Zamenjuje celu mrežu nastavnika. Prazna mreža bez beleške i oznake briše unos."""
    semester = get_or_404(session, Semester, semester_id, "Semestar ne postoji.")
    get_or_404(session, Teacher, teacher_id, "Nastavnik ne postoji.")
    before = availability_out(teacher_id, time_window.teacher_windows(session, semester_id, teacher_id))

    def window(kind: Kind, cells: list, **rest) -> dict:
        return {"subject": time_window.TEACHER, "subject_id": teacher_id, "kind": kind, "cells": cells, **rest}

    rows = []
    if data.unavailable or data.avoid or data.prefer or data.note or data.no_restrictions:
        entry = window(Kind.UNAVAILABLE, data.unavailable, note=data.note, no_restrictions=data.no_restrictions)
        rows.append((entry, 1, True))
    if data.avoid:
        rows.append((window(Kind.AVOID, data.avoid), data.avoid_priority, False))
    if data.prefer:
        rows.append((window(Kind.PREFER, data.prefer), data.prefer_priority, False))

    time_window.delete_teacher_windows(session, teacher_id, semester_id)
    try:
        for parameters, weight, is_hard in rows:
            session.add(new_constraint(session, semester, time_window.NAME, parameters, weight, is_hard))
    except InvalidConstraint as error:
        session.rollback()
        raise HTTPException(status_code=422, detail=str(error)) from error
    session.flush()

    after = availability_out(teacher_id, time_window.teacher_windows(session, semester_id, teacher_id))
    session.add(
        ChangeLog(
            entity="availability",
            entity_id=teacher_id,
            action="update",
            details={"semester_id": semester_id, "from": summary(before), "to": summary(after)},
        )
    )
    session.commit()
    return after


@router.get("/schedule-versions/{version_id}/evaluation", response_model=EvaluationOut)
def get_evaluation(version_id: int, session: Session = Depends(get_session)):
    """Prekršena ograničenja i ocena verzije rasporeda, sa zbirom po nastavniku."""
    version = get_or_404(session, ScheduleVersion, version_id, "Verzija rasporeda ne postoji.")
    evaluation = evaluate(session, version)

    teachers: dict[int, TeacherScoreOut] = {}
    for violation in evaluation.violations:
        own = teachers.setdefault(
            violation.teacher_id, TeacherScoreOut(teacher_id=violation.teacher_id, score=0, hard_violations=0)
        )
        own.score += violation.penalty
        own.hard_violations += violation.is_hard
    return EvaluationOut(
        score=evaluation.score,
        hard_violations=evaluation.hard_violations,
        violations=[ViolationOut.model_validate(violation) for violation in evaluation.violations],
        teachers=sorted(teachers.values(), key=lambda own: own.teacher_id),
    )
