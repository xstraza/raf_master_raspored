"""Radnje nad verzijom rasporeda: preimenovanje, kopiranje, označavanje konačne i brisanje."""

from fastapi import APIRouter, Depends, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import audit
from app.api.errors import Conflict, count, get_or_404
from app.api.occupancy import final_version
from app.api.placements import unplaced_count
from app.api.schemas import ScheduleVersionCopy, ScheduleVersionPatch, ScheduleVersionRow
from app.constraints.evaluator import evaluate
from app.db import get_session
from app.models import Placement, ScheduleOrigin, ScheduleStatus, ScheduleVersion

router = APIRouter(tags=["verzije rasporeda"])

NAME_LENGTH = 255
COPY_SUFFIX = " (kopija)"
STARTED = "Semestar je pokrenut, pa se konačna verzija ne menja."


def row(session: Session, version: ScheduleVersion) -> ScheduleVersionRow:
    return ScheduleVersionRow(
        id=version.id,
        name=version.name,
        status=version.status,
        origin=version.origin,
        created_at=version.created_at,
        placements=count(session, Placement, Placement.schedule_version_id == version.id),
    )


def locked_version(session: Session, version_id: int) -> ScheduleVersion:
    """Verzija sa zaključanim redom, da se dve radnje nad istom verzijom ne bi preplele."""
    get_or_404(session, ScheduleVersion, version_id, "Verzija rasporeda ne postoji.")
    return session.scalars(
        select(ScheduleVersion)
        .where(ScheduleVersion.id == version_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    ).one()


def make_final(session: Session, version: ScheduleVersion) -> None:
    """Označava verziju kao konačnu. Dosadašnja konačna verzija semestra postaje nacrt."""
    hard = evaluate(session, version).hard_violations
    if hard:
        raise Conflict(f"Verzija ima prekršena tvrda ograničenja ({hard}), pa ne može da bude konačna.")
    unplaced = unplaced_count(session, version)
    if unplaced:
        raise Conflict(f"Verzija ima neraspoređene časove ({unplaced}), pa ne može da bude konačna.")
    current = final_version(session, version.semester_id)
    if current is not None:
        current.status = ScheduleStatus.DRAFT
        # Najviše jedna verzija semestra je konačna, pa se prva vraća u nacrt pre nego što druga to postane.
        session.flush()
    version.status = ScheduleStatus.FINAL


@router.patch("/schedule-versions/{version_id}", response_model=ScheduleVersionRow)
def update_schedule_version(version_id: int, data: ScheduleVersionPatch, session: Session = Depends(get_session)):
    """Menja naziv ili stanje verzije. Verzija sa prekršenim tvrdim ograničenjem ne može da bude konačna."""
    version = locked_version(session, version_id)
    before = {"name": version.name, "status": version.status}

    if data.name is not None:
        version.name = data.name
    if data.status is not None and data.status is not version.status:
        if version.semester.started:
            raise Conflict(STARTED)
        if data.status is ScheduleStatus.FINAL:
            make_final(session, version)
        else:
            version.status = ScheduleStatus.DRAFT

    changes = audit.difference(before, {"name": version.name, "status": version.status})
    if changes:
        audit.record(session, "schedule_version", version.id, "update", changes, subject=version.name, semester=version.semester)
    session.commit()
    return row(session, version)


@router.post(
    "/schedule-versions/{version_id}/copy", response_model=ScheduleVersionRow, status_code=status.HTTP_201_CREATED
)
def copy_schedule_version(version_id: int, data: ScheduleVersionCopy, session: Session = Depends(get_session)):
    """Pravi nacrt sa istim smeštajima i zaključavanjima. Izvorna verzija se ne menja."""
    source = get_or_404(session, ScheduleVersion, version_id, "Verzija rasporeda ne postoji.")
    name = data.name or f"{source.name[: NAME_LENGTH - len(COPY_SUFFIX)]}{COPY_SUFFIX}"
    copy = ScheduleVersion(
        semester_id=source.semester_id,
        name=name,
        origin=ScheduleOrigin.COPY,
        created_by=session.info.get(audit.USER_ID),
    )
    copy.placements = [
        Placement(
            class_session_id=placement.class_session_id,
            room_id=placement.room_id,
            day=placement.day,
            start_slot=placement.start_slot,
            locked=placement.locked,
        )
        for placement in session.scalars(
            select(Placement).where(Placement.schedule_version_id == source.id).order_by(Placement.id)
        )
    ]
    session.add(copy)
    session.flush()
    details = {"copied_from": source.name, "placed": len(copy.placements)}
    audit.record(session, "schedule_version", copy.id, "create", details, subject=copy.name, semester=source.semester)
    session.commit()
    return row(session, copy)


@router.delete("/schedule-versions/{version_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_schedule_version(version_id: int, session: Session = Depends(get_session)):
    """Briše nacrt sa njegovim smeštajima. Konačna verzija se prvo vraća u nacrt."""
    version = locked_version(session, version_id)
    if version.status is ScheduleStatus.FINAL:
        raise Conflict("Konačna verzija se ne briše. Prvo označite drugu verziju kao konačnu ili ovu vratite u nacrt.")
    details = {"placed": count(session, Placement, Placement.schedule_version_id == version.id)}
    audit.record(session, "schedule_version", version.id, "delete", details, subject=version.name, semester=version.semester)
    session.delete(version)
    session.commit()
