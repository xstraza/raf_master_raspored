"""Ono što u pokrenutom semestru odstupa od tipske nedelje, vezano za datume."""

import datetime

from sqlalchemy import CheckConstraint, ForeignKey, Index, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base
from app.models.master import Room
from app.models.semester import Semester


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
