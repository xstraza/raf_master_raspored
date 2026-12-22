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


def in_semester(semester: Semester, day: datetime.date) -> bool:
    """Da li je datum između prvog i poslednjeg dana nastave pokrenutog semestra."""
    return semester.started and semester.start_date <= day <= semester.end_date


def non_teaching_label(semester: Semester, day: datetime.date) -> str | None:
    """Naziv neradnog perioda u kom je datum, ili ništa."""
    for period in semester.non_teaching_periods:
        if period.from_date <= day <= period.to_date:
            return period.label
    return None


def teaches_on(semester: Semester, day: datetime.date) -> bool:
    """Da li se tog datuma izvodi tipska nedelja."""
    return in_semester(semester, day) and non_teaching_label(semester, day) is None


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


def occurrences_on(semester: Semester, placements: list[Placement], day: datetime.date) -> list[Occurrence]:
    """Termini časova koji se održavaju određenog datuma."""
    return [occurrence for occurrence in week_occurrences(semester, placements, week_start(day)) if occurrence.date == day]


def overlaps(start: int, duration: int, other_start: int, other_duration: int) -> bool:
    """Da li dva termina istog dana dele bar jedan slot."""
    return start < other_start + other_duration and other_start < start + duration


def format_date(day: datetime.date) -> str:
    """Datum kako se piše u porukama: 5. 10. 2026."""
    return f"{day.day}. {day.month}. {day.year}."
