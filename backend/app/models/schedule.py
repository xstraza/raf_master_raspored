"""Verzije rasporeda, smeštaji, pokretanja generisanja i evidencija izmena."""

import datetime
import enum

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, String, Text, UniqueConstraint, event, func, inspect
from sqlalchemy.orm import Mapped, Session, mapped_column, relationship
from sqlalchemy.sql import expression

from app.db import Base
from app.models.master import Room, User
from app.models.semester import ClassSession, Semester, Term
from app.models.types import JSON_OBJECT_DEFAULT, JSONB, enum_column


class ScheduleStatus(enum.Enum):
    DRAFT = "draft"  # nacrt
    FINAL = "final"  # konačna


class ScheduleOrigin(enum.Enum):
    GENERATED = "generated"  # generisana
    MANUAL = "manual"  # ručna
    COPY = "copy"  # kopija


class GenerationStatus(enum.Enum):
    QUEUED = "queued"  # na čekanju
    RUNNING = "running"  # u toku
    DONE = "done"  # završeno
    FAILED = "failed"  # neuspelo
    CANCELLED = "cancelled"  # prekinuto


class ScheduleVersion(Base):
    """Jedan kompletan predlog rasporeda za semestar."""

    __tablename__ = "schedule_versions"
    __table_args__ = (
        # Najviše jedna konačna verzija po semestru.
        Index(
            "uq_schedule_versions_final_per_semester",
            "semester_id",
            unique=True,
            postgresql_where=expression.text("status = 'final'"),
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    semester_id: Mapped[int] = mapped_column(ForeignKey("semesters.id", ondelete="CASCADE"))
    name: Mapped[str] = mapped_column(String(255))
    status: Mapped[ScheduleStatus] = mapped_column(
        enum_column(ScheduleStatus), default=ScheduleStatus.DRAFT, server_default=ScheduleStatus.DRAFT.value
    )
    origin: Mapped[ScheduleOrigin] = mapped_column(enum_column(ScheduleOrigin))
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    created_at: Mapped[datetime.datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    semester: Mapped[Semester] = relationship()
    creator: Mapped[User | None] = relationship()
    placements: Mapped[list["Placement"]] = relationship(
        back_populates="schedule_version", cascade="all, delete-orphan"
    )


class FinalVersionLocked(Exception):
    """Pokušaj da se konačna verzija pokrenutog semestra obriše, vrati u nacrt ili zameni."""


@event.listens_for(Session, "before_flush")
def keep_final_version_of_started_semester(session: Session, flush_context, instances) -> None:
    """Dok je semestar pokrenut, njegova konačna verzija ostaje konačna i nijedna druga to ne postaje.

    Pravilo je ovde, a ne u jednom zahtevu, da bi važilo za svaki budući put do verzija.
    """
    for version in session.deleted:
        if isinstance(version, ScheduleVersion) and version.status is ScheduleStatus.FINAL and version.semester.started:
            raise FinalVersionLocked("Semestar je pokrenut, pa konačna verzija ne može da se obriše.")
    for version in session.dirty:
        if not isinstance(version, ScheduleVersion) or not inspect(version).attrs.status.history.has_changes():
            continue
        if version.semester.started:
            raise FinalVersionLocked("Semestar je pokrenut, pa se konačna verzija ne menja.")


class Placement(Base):
    """Smeštaj: dodela časa u verziji rasporeda. Trajanje je osobina časa."""

    __tablename__ = "placements"
    __table_args__ = (
        UniqueConstraint("schedule_version_id", "class_session_id"),
        CheckConstraint("day BETWEEN 0 AND 6", name="day_range"),
        CheckConstraint("start_slot >= 0", name="start_slot_non_negative"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    schedule_version_id: Mapped[int] = mapped_column(ForeignKey("schedule_versions.id", ondelete="CASCADE"))
    class_session_id: Mapped[int] = mapped_column(ForeignKey("class_sessions.id", ondelete="CASCADE"))
    room_id: Mapped[int] = mapped_column(ForeignKey("rooms.id"))
    day: Mapped[int]  # 0 je ponedeljak
    start_slot: Mapped[int]  # 0 je prvi slot u danu
    locked: Mapped[bool] = mapped_column(default=False, server_default=expression.false())

    schedule_version: Mapped[ScheduleVersion] = relationship(back_populates="placements")
    class_session: Mapped[ClassSession] = relationship()
    room: Mapped[Room] = relationship()


class GenerationRun(Base):
    """Jedan zahtev generatoru i njegov ishod."""

    __tablename__ = "generation_runs"

    id: Mapped[int] = mapped_column(primary_key=True)
    semester_id: Mapped[int] = mapped_column(ForeignKey("semesters.id", ondelete="CASCADE"))
    requested_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    status: Mapped[GenerationStatus] = mapped_column(
        enum_column(GenerationStatus),
        default=GenerationStatus.QUEUED,
        server_default=GenerationStatus.QUEUED.value,
    )
    settings: Mapped[dict] = mapped_column(JSONB, default=dict, server_default=JSON_OBJECT_DEFAULT)
    error_message: Mapped[str | None] = mapped_column(Text)
    # Ishod uspešnog pokretanja: potpun ili delimičan, neraspoređeni časovi sa razlogom i ocena pri upisu.
    result: Mapped[dict | None] = mapped_column(JSONB)
    created_at: Mapped[datetime.datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    started_at: Mapped[datetime.datetime | None] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime.datetime | None] = mapped_column(DateTime(timezone=True))
    # Verzija koju je pokretanje napravilo, ako je uspelo.
    schedule_version_id: Mapped[int | None] = mapped_column(
        ForeignKey("schedule_versions.id", ondelete="SET NULL")
    )

    semester: Mapped[Semester] = relationship()
    requester: Mapped[User | None] = relationship()
    schedule_version: Mapped[ScheduleVersion | None] = relationship()


class ChangeLog(Base):
    """Evidencija izmena: ko je, kada i šta promenio.

    Zapis je čitljiv i kad izmenjeni podatak više ne postoji: `subject` je njegov naziv u
    trenutku izmene, a semestar je upisan godinom i delom godine, ne identifikatorom.
    Uvoz briše i ponovo numeriše ostale tabele, a ovu ne dira.
    """

    __tablename__ = "change_logs"
    __table_args__ = (Index("ix_change_logs_semester", "academic_year", "term"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    at: Mapped[datetime.datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    entity: Mapped[str] = mapped_column(String(100))
    entity_id: Mapped[int | None]
    action: Mapped[str] = mapped_column(String(50))
    # Na čemu je izmena, na primer "Kompajleri, predavanja, Petrović".
    subject: Mapped[str | None] = mapped_column(String(255))
    # Semestar na koji se izmena odnosi. Prazno za matične podatke i uvoz.
    academic_year: Mapped[str | None] = mapped_column(String(9))
    term: Mapped[Term | None] = mapped_column(enum_column(Term))
    details: Mapped[dict] = mapped_column(JSONB, default=dict, server_default=JSON_OBJECT_DEFAULT)

    user: Mapped[User | None] = relationship()
