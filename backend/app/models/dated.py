"""Ono što u pokrenutom semestru odstupa od tipske nedelje, vezano za datume."""

import datetime

from sqlalchemy import CheckConstraint, ForeignKey, Index, String, UniqueConstraint, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base
from app.models.master import Room
from app.models.semester import ClassSession, Semester


class NonTeachingPeriod(Base):
    """Neradni period: opseg datuma u kom se tipska nedelja ne izvodi, na primer praznik."""

    __tablename__ = "non_teaching_periods"
    __table_args__ = (CheckConstraint("from_date <= to_date", name="from_before_to"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    semester_id: Mapped[int] = mapped_column(ForeignKey("semesters.id", ondelete="CASCADE"))
    from_date: Mapped[datetime.date]
    to_date: Mapped[datetime.date]
    label: Mapped[str] = mapped_column(String(255))

    semester: Mapped[Semester] = relationship(back_populates="non_teaching_periods")


class Event(Base):
    """Događaj: jednokratno zauzeće jedne učionice na određeni datum. Ne zauzima nastavnike ni grupe."""

    __tablename__ = "events"
    __table_args__ = (
        CheckConstraint("start_slot >= 0", name="start_slot_non_negative"),
        CheckConstraint("duration_slots >= 1", name="duration_slots_positive"),
        Index("ix_events_semester_id_date", "semester_id", "date"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    semester_id: Mapped[int] = mapped_column(ForeignKey("semesters.id", ondelete="CASCADE"))
    room_id: Mapped[int] = mapped_column(ForeignKey("rooms.id"))
    title: Mapped[str] = mapped_column(String(255))
    date: Mapped[datetime.date]
    start_slot: Mapped[int]  # 0 je prvi slot u danu
    # Bez ograničenja od 4 slota: događaj može da traje ceo dan.
    duration_slots: Mapped[int]

    semester: Mapped[Semester] = relationship(back_populates="events")
    room: Mapped[Room] = relationship()


class OccurrenceChange(Base):
    """Izmena termina: jedan termin časa je otkazan, sa opcionom nadoknadom na drugi datum.

    Vezuje se za čas i nastavnu nedelju, a ne za prvobitni datum, pa ostaje ispravna
    i ako se čas kasnije trajno pomeri. Prvobitni datum se čuva radi prikaza.
    """

    __tablename__ = "occurrence_changes"
    __table_args__ = (
        UniqueConstraint("class_session_id", "week_start"),
        CheckConstraint("EXTRACT(ISODOW FROM week_start) = 1", name="week_start_is_monday"),
        # Nadoknada ima datum, slot i učionicu, ili je nema.
        CheckConstraint(
            "(new_date IS NULL AND new_start_slot IS NULL AND new_room_id IS NULL)"
            " OR (new_date IS NOT NULL AND new_start_slot IS NOT NULL AND new_room_id IS NOT NULL)",
            name="makeup_is_whole",
        ),
        CheckConstraint("new_start_slot >= 0", name="new_start_slot_non_negative"),
        CheckConstraint("NOT no_makeup OR new_date IS NULL", name="no_makeup_has_no_makeup"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    class_session_id: Mapped[int] = mapped_column(ForeignKey("class_sessions.id", ondelete="CASCADE"))
    # Ponedeljak nastavne nedelje čiji se termin menja.
    week_start: Mapped[datetime.date]
    original_date: Mapped[datetime.date]
    reason: Mapped[str | None] = mapped_column(String(255))
    # Slot i učionica otkazanog termina. Prazno kod izmena nastalih pre nego što su se čuvali.
    original_start_slot: Mapped[int | None]
    original_room_id: Mapped[int | None] = mapped_column(ForeignKey("rooms.id"))
    new_date: Mapped[datetime.date | None]
    new_start_slot: Mapped[int | None]
    new_room_id: Mapped[int | None] = mapped_column(ForeignKey("rooms.id"))
    # Izričito označeno da se čas neće nadoknaditi.
    no_makeup: Mapped[bool] = mapped_column(default=False, server_default=text("false"))

    class_session: Mapped[ClassSession] = relationship()
    new_room: Mapped[Room | None] = relationship(foreign_keys=[new_room_id])
    original_room: Mapped[Room | None] = relationship(foreign_keys=[original_room_id])


class PlacementChange(Base):
    """Trajno pomeranje: od jedne nastavne nedelje do kraja semestra čas je u drugom danu, slotu ili učionici.

    Čas može da ih ima više. U svakoj nedelji važi poslednje koje je počelo, a ako
    nijedno nije, smeštaj iz konačne verzije.
    """

    __tablename__ = "placement_changes"
    __table_args__ = (
        UniqueConstraint("class_session_id", "week_start"),
        CheckConstraint("EXTRACT(ISODOW FROM week_start) = 1", name="week_start_is_monday"),
        CheckConstraint("day >= 0 AND day <= 6", name="day_in_week"),
        CheckConstraint("start_slot >= 0", name="start_slot_non_negative"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    class_session_id: Mapped[int] = mapped_column(ForeignKey("class_sessions.id", ondelete="CASCADE"))
    # Ponedeljak prve nastavne nedelje u kojoj pomeranje važi.
    week_start: Mapped[datetime.date]
    day: Mapped[int]
    start_slot: Mapped[int]
    room_id: Mapped[int] = mapped_column(ForeignKey("rooms.id"))

    class_session: Mapped[ClassSession] = relationship()
    room: Mapped[Room] = relationship()
