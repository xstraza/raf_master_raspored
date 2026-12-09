"""Čitač JSON fajla sa rasporedom: raspodela sa časovima, grupama, učionicama i terminima.

Fajl pravi app.importing.convert iz rasporeda koji je u upotrebi. Zapisi o
raspodeli imaju isti oblik kao u fajlu sa raspodelom, a svaki nosi i spisak
časova. Nastavnik ili predmet kog nema u softveru za raspodelu nema identifikator.
"""

from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from app.importing.data import (
    AllocationData,
    CourseData,
    GroupData,
    ImportData,
    ImportFileError,
    RoomData,
    SessionData,
    TeacherData,
)
from app.importing.json_reader import CLASS_TYPES, MANDATORY, TITLES, describe, parse_allocation, read_json
from app.models import Term

TERMS = {"zimski": Term.WINTER, "letnji": Term.SUMMER}


class RawTeacher(BaseModel):
    model_config = ConfigDict(extra="ignore")

    id: int | None
    first_name: str = Field(alias="firstName")
    last_name: str = Field(alias="lastName")
    email: str | None = None
    title: str


class RawSubject(BaseModel):
    model_config = ConfigDict(extra="ignore")

    id: int | None
    name: str
    study_program: str = Field(alias="studyProgram")
    semester: int
    lecture_hours: int = Field(alias="lectureHours")
    exercise_hours: int = Field(alias="exerciseHours")
    practicum_hours: int | None = Field(default=None, alias="practicumHours")
    mandatory: str | None = None
    lecture_sessions: int = Field(alias="lectureSessions")
    exercise_sessions: int = Field(alias="exerciseSessions")


class RawSession(BaseModel):
    model_config = ConfigDict(extra="ignore")

    groups: list[str]
    room: str
    day: int
    start_slot: int = Field(alias="startSlot")
    duration_slots: int = Field(alias="durationSlots")


class RawRecord(BaseModel):
    model_config = ConfigDict(extra="ignore")

    id: int | None
    teacher: RawTeacher
    subject: RawSubject
    class_type: str = Field(alias="classType")
    sessions: list[RawSession]


class RawRoom(BaseModel):
    model_config = ConfigDict(extra="ignore")

    name: str
    type: str | None = None


class RawGroup(BaseModel):
    model_config = ConfigDict(extra="ignore")

    name: str
    study_program: str | None = Field(default=None, alias="studyProgram")
    study_year: int | None = Field(default=None, alias="studyYear")


class RawSchedule(BaseModel):
    model_config = ConfigDict(extra="ignore")

    term: str
    schedule_name: str | None = Field(default=None, alias="scheduleName")
    rooms: list[RawRoom]
    groups: list[RawGroup]
    allocations: list[dict]


def read_import_file(path: Path) -> ImportData:
    """Čita fajl sa raspodelom (spisak) ili fajl sa rasporedom (objekat)."""
    content = read_json(path)
    return parse_schedule(content) if isinstance(content, dict) else parse_allocation(content)


def parse_schedule(content: dict) -> ImportData:
    try:
        raw = RawSchedule.model_validate(content)
    except ValidationError as error:
        raise ImportFileError(describe(None, error)) from None
    if raw.term not in TERMS:
        raise ImportFileError([f"Nepoznat semestar „{raw.term}”."])

    errors: list[str] = []
    # Nastavnik i predmet bez identifikatora prepoznaju se po imenu i dobijaju negativan broj.
    local_ids: dict[tuple, int] = {}
    teachers: dict[int, TeacherData] = {}
    courses: dict[int, CourseData] = {}
    allocations: list[AllocationData] = []

    def key_for(kind: str, id: int | None, *name: str) -> int:
        return id if id is not None else local_ids.setdefault((kind, *name), -len(local_ids) - 1)

    for position, item in enumerate(raw.allocations, start=1):
        try:
            record = RawRecord.model_validate(item)
        except ValidationError as error:
            errors.extend(describe(position, error))
            continue
        where = f"Zapis {position}"

        title = TITLES.get(record.teacher.title)
        class_type = CLASS_TYPES.get(record.class_type)
        mandatory = None if record.subject.mandatory is None else MANDATORY.get(record.subject.mandatory)
        if title is None:
            errors.append(f"{where}: nepoznato zvanje „{record.teacher.title}”.")
        if class_type is None:
            errors.append(f"{where}: nepoznat tip nastave „{record.class_type}”.")
        if record.subject.mandatory is not None and mandatory is None:
            errors.append(f"{where}: nepoznata vrednost „{record.subject.mandatory}” za obaveznost.")
        if title is None or class_type is None or (record.subject.mandatory is not None and mandatory is None):
            continue

        teacher = TeacherData(
            external_id=key_for("teacher", record.teacher.id, record.teacher.first_name, record.teacher.last_name),
            first_name=record.teacher.first_name.strip(),
            last_name=record.teacher.last_name.strip(),
            email=record.teacher.email or None,
            title=title,
        )
        subject = record.subject
        course = CourseData(
            external_id=key_for("course", subject.id, subject.name),
            name=subject.name.strip(),
            study_program_codes=tuple(subject.study_program.split()),
            for_repeaters=False,
            study_semester=subject.semester,
            lecture_hours=subject.lecture_hours,
            exercise_hours=subject.exercise_hours,
            practicum_hours=subject.practicum_hours,
            mandatory=mandatory,
            lecture_sessions=subject.lecture_sessions,
            exercise_sessions=subject.exercise_sessions,
        )
        if teachers.setdefault(teacher.external_id, teacher) != teacher:
            errors.append(f"{where}: nastavnik {teacher.last_name} je ranije naveden sa drugačijim podacima.")
        if courses.setdefault(course.external_id, course) != course:
            errors.append(f"{where}: predmet „{course.name}” je ranije naveden sa drugačijim podacima.")
        allocations.append(
            AllocationData(
                external_id=record.id,
                teacher_external_id=teacher.external_id,
                course_external_id=course.external_id,
                class_type=class_type,
                session_count=len(record.sessions),
                sessions=tuple(
                    SessionData(
                        group_names=tuple(s.groups),
                        room_name=s.room,
                        day=s.day,
                        start_slot=s.start_slot,
                        duration_slots=s.duration_slots,
                    )
                    for s in record.sessions
                ),
            )
        )

    if errors:
        raise ImportFileError(errors)
    return ImportData(
        teachers=list(teachers.values()),
        courses=list(courses.values()),
        allocations=allocations,
        rooms=[RoomData(name=r.name, room_type=r.type) for r in raw.rooms],
        groups=[GroupData(name=g.name, study_program_code=g.study_program, study_year=g.study_year) for g in raw.groups],
        term=TERMS[raw.term],
        schedule_name=raw.schedule_name,
    )
