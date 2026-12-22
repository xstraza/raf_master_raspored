"""Raspored po datumima: šta se od tipske nedelje održava u jednoj nastavnoj nedelji.

Raspored po datumima se ne čuva. Za svaku nedelju se računa iz smeštaja konačne
verzije i onoga što od nje odstupa.
"""

import datetime
from dataclasses import dataclass, field

from app.models import OccurrenceChange, Placement, Room, Semester


def week_start(day: datetime.date) -> datetime.date:
    """Ponedeljak nedelje u kojoj je dan."""
    return day - datetime.timedelta(days=day.weekday())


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


def overlaps(start: int, duration: int, other_start: int, other_duration: int) -> bool:
    """Da li dva termina istog dana dele bar jedan slot."""
    return start < other_start + other_duration and other_start < start + duration


def format_date(day: datetime.date) -> str:
    """Datum kako se piše u porukama: 5. 10. 2026."""
    return f"{day.day}. {day.month}. {day.year}."


@dataclass(frozen=True)
class Occurrence:
    """Termin časa: jedno održavanje časa, na određeni datum."""

    placement: Placement
    date: datetime.date
    start_slot: int
    room: Room

    @property
    def duration_slots(self) -> int:
        return self.placement.class_session.duration_slots

    @property
    def course_name(self) -> str:
        return self.placement.class_session.allocation.course.name


@dataclass(frozen=True)
class Calendar:
    """Sve od čega zavisi raspored po datumima jednog semestra: tipska nedelja i odstupanja od nje."""

    semester: Semester
    placements: list[Placement]
    changes: list[OccurrenceChange] = field(default_factory=list)

    def change_for(self, class_session_id: int, monday: datetime.date) -> OccurrenceChange | None:
        """Izmena termina časa u nedelji koja počinje datim ponedeljkom."""
        for change in self.changes:
            if change.class_session_id == class_session_id and change.week_start == monday:
                return change
        return None

    def regular(self, placement: Placement, monday: datetime.date) -> Occurrence | None:
        """Redovan termin časa u nedelji, bez izmena termina, ili ništa ako tada nema nastave."""
        day = monday + datetime.timedelta(days=placement.day)
        if not teaches_on(self.semester, day):
            return None
        return Occurrence(placement=placement, date=day, start_slot=placement.start_slot, room=placement.room)

    def in_week(self, placement: Placement, monday: datetime.date) -> Occurrence | None:
        """Šta važi za čas u nedelji: redovan termin, ili ništa ako ga nema ili je otkazan."""
        if self.change_for(placement.class_session_id, monday) is not None:
            return None
        return self.regular(placement, monday)

    def week(self, monday: datetime.date) -> list[Occurrence]:
        """Termini svih časova u jednoj nedelji, po datumu i početku."""
        found = (self.in_week(placement, monday) for placement in self.placements)
        return sorted(
            (occurrence for occurrence in found if occurrence is not None),
            key=lambda occurrence: (occurrence.date, occurrence.start_slot, occurrence.placement.id),
        )

    def on(self, day: datetime.date) -> list[Occurrence]:
        """Termini časova koji se održavaju određenog datuma."""
        return [occurrence for occurrence in self.week(week_start(day)) if occurrence.date == day]
