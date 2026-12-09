"""Matični podaci: traju kroz semestre."""

import enum

from sqlalchemy import CheckConstraint, Column, ForeignKey, String, Table
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base
from app.models.types import JSON_LIST_DEFAULT, JSONB, enum_column


class TeacherTitle(enum.Enum):
    TEACHER = "teacher"  # nastavnik
    ASSISTANT = "assistant"  # saradnik


class User(Base):
    """Korisnik: osoba koja pravi raspored."""

    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(255), unique=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    full_name: Mapped[str] = mapped_column(String(255))


class Teacher(Base):
    """Nastavnik ili saradnik. Podatak u sistemu, nema nalog."""

    __tablename__ = "teachers"

    id: Mapped[int] = mapped_column(primary_key=True)
    external_id: Mapped[int | None] = mapped_column(unique=True)
    first_name: Mapped[str] = mapped_column(String(100))
    last_name: Mapped[str] = mapped_column(String(100))
    email: Mapped[str | None] = mapped_column(String(255), unique=True)
    title: Mapped[TeacherTitle] = mapped_column(enum_column(TeacherTitle))


course_study_programs = Table(
    "course_study_programs",
    Base.metadata,
    Column("course_id", ForeignKey("courses.id", ondelete="CASCADE"), primary_key=True),
    Column("study_program_id", ForeignKey("study_programs.id", ondelete="CASCADE"), primary_key=True),
)


class StudyProgram(Base):
    """Studijski program, na primer RN ili SI."""

    __tablename__ = "study_programs"

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(20), unique=True)
    name: Mapped[str | None] = mapped_column(String(255))

    courses: Mapped[list["Course"]] = relationship(
        secondary=course_study_programs, back_populates="study_programs"
    )


class Course(Base):
    """Predmet sa nedeljnim fondom časova."""

    __tablename__ = "courses"
    __table_args__ = (CheckConstraint("study_semester BETWEEN 1 AND 8", name="study_semester_range"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    external_id: Mapped[int | None] = mapped_column(unique=True)
    name: Mapped[str] = mapped_column(String(255))
    # Semestar studija (1 do 8), ne školski semestar.
    study_semester: Mapped[int]
    lecture_hours: Mapped[int] = mapped_column(default=0)
    exercise_hours: Mapped[int] = mapped_column(default=0)
    practicum_hours: Mapped[int | None]
    # Prazno kad izvor podataka ne kaže da li je predmet obavezan.
    mandatory: Mapped[bool | None]
    lecture_sessions: Mapped[int] = mapped_column(default=0)
    exercise_sessions: Mapped[int] = mapped_column(default=0)

    study_programs: Mapped[list[StudyProgram]] = relationship(
        secondary=course_study_programs, back_populates="courses"
    )


class Room(Base):
    """Učionica."""

    __tablename__ = "rooms"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100), unique=True)
    capacity: Mapped[int | None]
    room_type: Mapped[str | None] = mapped_column(String(50))
    equipment: Mapped[list[str]] = mapped_column(JSONB, default=list, server_default=JSON_LIST_DEFAULT)
