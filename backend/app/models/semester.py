"""Podaci jednog semestra: grupe, raspodela, časovi i ograničenja."""

import datetime
import enum

from sqlalchemy import CheckConstraint, Column, ForeignKey, String, Table, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.sql import expression

from app.db import Base
from app.models.master import Course, StudyProgram, Teacher
from app.models.types import JSON_LIST_DEFAULT, JSON_OBJECT_DEFAULT, JSONB, enum_column


class Term(enum.Enum):
    WINTER = "winter"  # zimski
    SUMMER = "summer"  # letnji


class ClassType(enum.Enum):
    LECTURE = "lecture"  # predavanja
    EXERCISE = "exercise"  # vežbe


class Semester(Base):
    """Školska godina i zimski ili letnji deo, sa mrežom termina."""

    __tablename__ = "semesters"
    __table_args__ = (
        UniqueConstraint("academic_year", "term"),
        # Semestar je pokrenut kad ima oba datuma. Jedan bez drugog ne postoji.
        CheckConstraint(
            "(start_date IS NULL AND end_date IS NULL)"
            " OR (start_date IS NOT NULL AND end_date IS NOT NULL AND start_date <= end_date)",
            name="start_before_end",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    academic_year: Mapped[str] = mapped_column(String(9))  # na primer "2026/27"
    term: Mapped[Term] = mapped_column(enum_column(Term))
    # Radni dani, 0 je ponedeljak.
    days: Mapped[list[int]] = mapped_column(
        JSONB, default=lambda: [0, 1, 2, 3, 4], server_default=expression.text("'[0, 1, 2, 3, 4]'::jsonb")
    )
    first_slot_start: Mapped[datetime.time] = mapped_column(
        default=datetime.time(9, 15), server_default=expression.text("'09:15'")
    )
    slots_per_day: Mapped[int] = mapped_column(default=12, server_default="12")
    slot_minutes: Mapped[int] = mapped_column(default=60, server_default="60")
    # Prvi i poslednji dan nastave. Prazno dok semestar nije pokrenut.
    start_date: Mapped[datetime.date | None]
    end_date: Mapped[datetime.date | None]

    student_groups: Mapped[list["StudentGroup"]] = relationship(
        back_populates="semester", cascade="all, delete-orphan"
    )
    allocations: Mapped[list["Allocation"]] = relationship(
        back_populates="semester", cascade="all, delete-orphan"
    )
    constraints: Mapped[list["Constraint"]] = relationship(
        back_populates="semester", cascade="all, delete-orphan"
    )
    non_teaching_periods: Mapped[list["NonTeachingPeriod"]] = relationship(  # noqa: F821
        back_populates="semester", cascade="all, delete-orphan", order_by="NonTeachingPeriod.from_date"
    )
    events: Mapped[list["Event"]] = relationship(back_populates="semester", cascade="all, delete-orphan")  # noqa: F821

    @property
    def started(self) -> bool:
        """Pokrenut semestar: konačna verzija važi po datumima i više se ne menja kao tipska nedelja."""
        return self.start_date is not None


class StudentGroup(Base):
    """Grupa studenata. Ponovci na predmetu su grupa bez studijskog programa."""

    __tablename__ = "student_groups"
    __table_args__ = (UniqueConstraint("semester_id", "name"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    semester_id: Mapped[int] = mapped_column(ForeignKey("semesters.id", ondelete="CASCADE"))
    study_program_id: Mapped[int | None] = mapped_column(ForeignKey("study_programs.id"))
    # Grupa ponovaca nosi naziv predmeta, pa naziv može biti dugačak.
    name: Mapped[str] = mapped_column(String(300))
    study_year: Mapped[int | None]
    size: Mapped[int | None]

    semester: Mapped[Semester] = relationship(back_populates="student_groups")
    study_program: Mapped[StudyProgram | None] = relationship()


class Allocation(Base):
    """Raspodela: nastavnik drži tip nastave iz predmeta u zadatom broju termina."""

    __tablename__ = "allocations"

    id: Mapped[int] = mapped_column(primary_key=True)
    external_id: Mapped[int | None]
    semester_id: Mapped[int] = mapped_column(ForeignKey("semesters.id", ondelete="CASCADE"))
    teacher_id: Mapped[int] = mapped_column(ForeignKey("teachers.id"))
    course_id: Mapped[int] = mapped_column(ForeignKey("courses.id"))
    class_type: Mapped[ClassType] = mapped_column(enum_column(ClassType))
    session_count: Mapped[int]

    semester: Mapped[Semester] = relationship(back_populates="allocations")
    teacher: Mapped[Teacher] = relationship()
    course: Mapped[Course] = relationship()
    class_sessions: Mapped[list["ClassSession"]] = relationship(
        back_populates="allocation", cascade="all, delete-orphan", order_by="ClassSession.ordinal"
    )


class_session_student_groups = Table(
    "class_session_student_groups",
    Base.metadata,
    Column("class_session_id", ForeignKey("class_sessions.id", ondelete="CASCADE"), primary_key=True),
    Column("student_group_id", ForeignKey("student_groups.id", ondelete="CASCADE"), primary_key=True),
)


class ClassSession(Base):
    """Čas: jedan nedeljni čas, jedinica koju generator raspoređuje."""

    __tablename__ = "class_sessions"
    __table_args__ = (
        UniqueConstraint("allocation_id", "ordinal"),
        CheckConstraint("duration_slots BETWEEN 1 AND 4", name="duration_slots_range"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    allocation_id: Mapped[int] = mapped_column(ForeignKey("allocations.id", ondelete="CASCADE"))
    # Nasleđuje se iz raspodele, ali pojedinačan čas može da preuzme druga osoba.
    teacher_id: Mapped[int] = mapped_column(ForeignKey("teachers.id"))
    ordinal: Mapped[int]
    duration_slots: Mapped[int]
    required_room_type: Mapped[str | None] = mapped_column(String(50))
    required_equipment: Mapped[list[str]] = mapped_column(
        JSONB, default=list, server_default=JSON_LIST_DEFAULT
    )

    allocation: Mapped[Allocation] = relationship(back_populates="class_sessions")
    teacher: Mapped[Teacher] = relationship()
    student_groups: Mapped[list[StudentGroup]] = relationship(secondary=class_session_student_groups)


class Constraint(Base):
    """Primerak ograničenja. Tip je definisan u kodu, a oblik parametara zavisi od tipa."""

    __tablename__ = "constraints"

    id: Mapped[int] = mapped_column(primary_key=True)
    semester_id: Mapped[int] = mapped_column(ForeignKey("semesters.id", ondelete="CASCADE"))
    type: Mapped[str] = mapped_column(String(100))
    parameters: Mapped[dict] = mapped_column(JSONB, default=dict, server_default=JSON_OBJECT_DEFAULT)
    weight: Mapped[int] = mapped_column(default=1, server_default="1")
    is_hard: Mapped[bool] = mapped_column(default=False, server_default=expression.false())

    semester: Mapped[Semester] = relationship(back_populates="constraints")
