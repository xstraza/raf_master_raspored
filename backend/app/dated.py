"""Raspored po datumima: šta se od tipske nedelje održava u jednoj nastavnoj nedelji.

Raspored po datumima se ne čuva. Za svaku nedelju se računa iz smeštaja konačne
verzije i onoga što od nje odstupa.
"""

import datetime
from dataclasses import dataclass, field

from app.models import OccurrenceChange, Placement, PlacementChange, Room, Semester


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
    # Izmena termina čija je ovo nadoknada. Prazno za redovan termin.
    makeup_of: OccurrenceChange | None = None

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
    # Trajna pomeranja svih časova semestra.
    moves: list[PlacementChange] = field(default_factory=list)

    def move_for(self, class_session_id: int, monday: datetime.date) -> PlacementChange | None:
        """Trajno pomeranje koje za čas važi u nedelji: poslednje koje je do tada počelo."""
        started = [m for m in self.moves if m.class_session_id == class_session_id and m.week_start <= monday]
        return max(started, key=lambda move: move.week_start, default=None)

    def weeks_from(self, monday: datetime.date) -> list[datetime.date]:
        """Ponedeljci nastavnih nedelja od date do poslednje u semestru."""
        first = max(monday, week_start(self.semester.start_date))
        count = (self.semester.end_date - first).days // 7 + 1
        return [first + datetime.timedelta(weeks=index) for index in range(max(count, 0))]

    def change_for(self, class_session_id: int, monday: datetime.date) -> OccurrenceChange | None:
        """Izmena termina časa u nedelji koja počinje datim ponedeljkom."""
        for change in self.changes:
            if change.class_session_id == class_session_id and change.week_start == monday:
                return change
        return None

    def regular(self, placement: Placement, monday: datetime.date) -> Occurrence | None:
        """Redovan termin časa u nedelji, bez izmena termina, ili ništa ako tada nema nastave."""
        slot = self.move_for(placement.class_session_id, monday) or placement
        day = monday + datetime.timedelta(days=slot.day)
        if not teaches_on(self.semester, day):
            return None
        return Occurrence(placement=placement, date=day, start_slot=slot.start_slot, room=slot.room)

    def in_week(self, placement: Placement, monday: datetime.date) -> Occurrence | None:
        """Šta važi za čas u nedelji: redovan termin, ili ništa ako ga nema ili je otkazan."""
        if self.change_for(placement.class_session_id, monday) is not None:
            return None
        return self.regular(placement, monday)

    def placement_of(self, class_session_id: int) -> Placement | None:
        return next((p for p in self.placements if p.class_session_id == class_session_id), None)

    def makeup(self, change: OccurrenceChange) -> Occurrence | None:
        """Nadoknada otkazanog termina, ili ništa ako još nije zakazana."""
        placement = self.placement_of(change.class_session_id)
        if change.new_date is None or placement is None:
            return None
        return Occurrence(
            placement=placement,
            date=change.new_date,
            start_slot=change.new_start_slot,
            room=change.new_room,
            makeup_of=change,
        )

    def week(self, monday: datetime.date) -> list[Occurrence]:
        """Termini svih časova u jednoj nedelji, redovni i nadoknade, po datumu i početku."""
        regular = (self.in_week(placement, monday) for placement in self.placements)
        makeups = (self.makeup(change) for change in self.changes)
        found = [occurrence for occurrence in regular if occurrence is not None]
        found += [o for o in makeups if o is not None and week_start(o.date) == monday]
        return sorted(found, key=lambda o: (o.date, o.start_slot, o.placement.id, o.makeup_of is not None))

    def on(self, day: datetime.date) -> list[Occurrence]:
        """Termini časova koji se održavaju određenog datuma."""
        return [occurrence for occurrence in self.week(week_start(day)) if occurrence.date == day]


def shared_resource(a: Occurrence, b: Occurrence) -> str | None:
    """Šta dva termina istog dana dele ako se preklapaju: učionicu, nastavnika ili grupu. Inače ništa."""
    if a.date != b.date or not overlaps(a.start_slot, a.duration_slots, b.start_slot, b.duration_slots):
        return None
    if a.room.id == b.room.id:
        return f"učionica {a.room.name}"
    session, other = a.placement.class_session, b.placement.class_session
    if session.teacher_id == other.teacher_id:
        return f"nastavnik {session.teacher.first_name} {session.teacher.last_name}"
    others = {group.id for group in other.student_groups}
    for group in sorted(session.student_groups, key=lambda group: group.name):
        if group.id in others:
            return f"grupa {group.name}"
    return None
