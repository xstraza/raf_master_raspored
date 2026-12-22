"""Raspored po datumima: šta se od tipske nedelje održava u jednoj nastavnoj nedelji.

Raspored po datumima se ne čuva. Za svaku nedelju se računa iz smeštaja konačne
verzije i onoga što od nje odstupa.
"""

import datetime
from dataclasses import dataclass

from app.models import Placement, Room, Semester


def week_start(day: datetime.date) -> datetime.date:
    """Ponedeljak nedelje u kojoj je dan."""
    return day - datetime.timedelta(days=day.weekday())


@dataclass(frozen=True)
class Occurrence:
    """Termin časa: jedno održavanje časa, na određeni datum."""

    placement: Placement
    date: datetime.date
    start_slot: int
    room: Room


def teaches_on(semester: Semester, day: datetime.date) -> bool:
    """Da li se tog datuma izvodi tipska nedelja."""
    return semester.started and semester.start_date <= day <= semester.end_date


def occurrence_in_week(semester: Semester, placement: Placement, monday: datetime.date) -> Occurrence | None:
    """Šta važi za čas u nedelji koja počinje datim ponedeljkom, ili ništa ako se tada ne održava."""
    day = monday + datetime.timedelta(days=placement.day)
    if not teaches_on(semester, day):
        return None
    return Occurrence(placement=placement, date=day, start_slot=placement.start_slot, room=placement.room)


def week_occurrences(
    semester: Semester, placements: list[Placement], monday: datetime.date
) -> list[Occurrence]:
    """Termini svih časova u jednoj nedelji, po datumu i početku."""
    found = (occurrence_in_week(semester, placement, monday) for placement in placements)
    return sorted(
        (occurrence for occurrence in found if occurrence is not None),
        key=lambda occurrence: (occurrence.date, occurrence.start_slot, occurrence.placement.id),
    )
