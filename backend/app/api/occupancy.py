"""Zauzetost po datumima: ko je i šta je zauzeto određenog dana u pokrenutom semestru."""

import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.api.placements import PLACEMENT_DETAILS
from app.dated import Calendar, Occurrence, format_date, overlaps, shared_resource
from app.models import (
    Allocation,
    ClassSession,
    Event,
    OccurrenceChange,
    Placement,
    PlacementChange,
    ScheduleStatus,
    ScheduleVersion,
    Semester,
)


def final_version(session: Session, semester_id: int) -> ScheduleVersion | None:
    return session.scalars(
        select(ScheduleVersion).where(
            ScheduleVersion.semester_id == semester_id, ScheduleVersion.status == ScheduleStatus.FINAL
        )
    ).first()


def placements_of(session: Session, version: ScheduleVersion | None) -> list[Placement]:
    """Smeštaji verzije sa svim što raspored prikazuje, ili ništa ako verzije nema."""
    if version is None:
        return []
    return list(
        session.scalars(
            select(Placement)
            .where(Placement.schedule_version_id == version.id)
            .options(*PLACEMENT_DETAILS)
            .order_by(Placement.day, Placement.start_slot, Placement.id)
        )
    )


def final_placements(session: Session, semester_id: int) -> list[Placement]:
    """Smeštaji konačne verzije, ili ništa ako je nema."""
    return placements_of(session, final_version(session, semester_id))


def occurrence_changes(session: Session, semester_id: int) -> list[OccurrenceChange]:
    """Izmene termina svih časova semestra, po prvobitnom datumu."""
    return list(
        session.scalars(
            select(OccurrenceChange)
            .join(OccurrenceChange.class_session)
            .join(ClassSession.allocation)
            .where(Allocation.semester_id == semester_id)
            .options(selectinload(OccurrenceChange.new_room), selectinload(OccurrenceChange.original_room))
            .order_by(OccurrenceChange.original_date, OccurrenceChange.id)
        )
    )


def placement_changes(session: Session, semester_id: int) -> list[PlacementChange]:
    """Trajna pomeranja svih časova semestra, po nedelji od koje važe."""
    return list(
        session.scalars(
            select(PlacementChange)
            .join(PlacementChange.class_session)
            .join(ClassSession.allocation)
            .where(Allocation.semester_id == semester_id)
            .options(selectinload(PlacementChange.room))
            .order_by(PlacementChange.week_start, PlacementChange.id)
        )
    )


def class_conflicts(session: Session, dated: Calendar, class_session_id: int, monday: datetime.date) -> list[str]:
    """Sva preklapanja redovnih termina jednog časa od date nedelje do kraja semestra, za poruku.

    Svaki termin se poredi sa ostalim časovima i nadoknadama tog datuma i sa
    događajima u njegovoj učionici. Otkazani termini se ne gledaju.
    """
    placement = dated.placement_of(class_session_id)
    weeks = dated.weeks_from(monday)
    if placement is None or not weeks:
        return []
    events = events_between(session, dated.semester.id, weeks[0], dated.semester.end_date)
    found = []
    for week in weeks:
        own = dated.in_week(placement, week)
        if own is None:
            continue
        for other in dated.on(own.date):
            shared = None if other.placement.id == placement.id else shared_resource(own, other)
            if shared is not None:
                found.append(f"{format_date(own.date)} sa časom „{other.course_name}” ({shared})")
        for event in events:
            taken = overlaps(own.start_slot, own.duration_slots, event.start_slot, event.duration_slots)
            if event.date == own.date and event.room_id == own.room.id and taken:
                found.append(f"{format_date(own.date)} sa događajem „{event.title}” (učionica {own.room.name})")
    return found


def calendar(session: Session, semester: Semester) -> Calendar:
    """Raspored po datumima semestra, kakav je sada u bazi."""
    return Calendar(
        semester=semester,
        placements=final_placements(session, semester.id),
        changes=occurrence_changes(session, semester.id),
        moves=placement_changes(session, semester.id),
    )


def events_between(
    session: Session, semester_id: int, first: datetime.date, last: datetime.date
) -> list[Event]:
    return list(
        session.scalars(
            select(Event)
            .where(Event.semester_id == semester_id, Event.date >= first, Event.date <= last)
            .options(selectinload(Event.room))
            .order_by(Event.date, Event.start_slot, Event.id)
        )
    )


def room_taken_by(
    session: Session,
    semester: Semester,
    room_id: int,
    day: datetime.date,
    start_slot: int,
    duration_slots: int,
    ignore_event_id: int | None = None,
) -> str | None:
    """Šta tog datuma zauzima učionicu u bar jednom od slotova, za poruku, ili ništa ako je slobodna."""
    for occurrence in calendar(session, semester).on(day):
        taken = overlaps(start_slot, duration_slots, occurrence.start_slot, occurrence.duration_slots)
        if occurrence.room.id == room_id and taken:
            return f"časom „{occurrence.course_name}”"
    for event in events_between(session, semester.id, day, day):
        taken = event.room_id == room_id and overlaps(start_slot, duration_slots, event.start_slot, event.duration_slots)
        if taken and event.id != ignore_event_id:
            return f"događajem „{event.title}”"
    return None


def makeup_conflict(session: Session, dated: Calendar, makeup: Occurrence) -> str | None:
    """Sa čim bi se nadoknada preklopila na svoj datum, za poruku, ili ništa ako je termin slobodan."""
    for other in dated.on(makeup.date):
        if other.makeup_of is not None and other.makeup_of is makeup.makeup_of:
            continue
        shared = shared_resource(makeup, other)
        if shared is not None:
            return f"Termin je zauzet. Nadoknada se preklapa sa časom „{other.course_name}” ({shared})."
    for event in events_between(session, dated.semester.id, makeup.date, makeup.date):
        taken = overlaps(makeup.start_slot, makeup.duration_slots, event.start_slot, event.duration_slots)
        if event.room_id == makeup.room.id and taken:
            return f"Učionica je zauzeta. Nadoknada se preklapa sa događajem „{event.title}”."
    return None


def class_meets_event(session: Session, semester: Semester, days: list[datetime.date]) -> str | None:
    """Prvo preklapanje nekog od datih datuma, za poruku: čas i događaj u istoj učionici, ili dva časa.

    Služi kad izmena vraća redovne časove na datume na kojima ih nije bilo.
    """
    if not days:
        return None
    dated = calendar(session, semester)
    events = events_between(session, semester.id, min(days), max(days))
    for day in sorted(days):
        occurrences = dated.on(day)
        for index, occurrence in enumerate(occurrences):
            for other in occurrences[index + 1 :]:
                shared = shared_resource(occurrence, other)
                if shared is not None:
                    return (
                        f"{format_date(day)} bi časovi „{occurrence.course_name}” i „{other.course_name}” "
                        f"bili u isto vreme, a dele: {shared}"
                    )
        for event in (event for event in events if event.date == day):
            for occurrence in occurrences:
                taken = overlaps(event.start_slot, event.duration_slots, occurrence.start_slot, occurrence.duration_slots)
                if occurrence.room.id == event.room_id and taken:
                    return (
                        f"{format_date(day)} bi čas „{occurrence.course_name}” i događaj „{event.title}” "
                        f"bili u učionici {event.room.name} u isto vreme"
                    )
    return None
