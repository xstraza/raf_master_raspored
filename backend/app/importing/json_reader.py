"""Čitač JSON fajla sa raspodelom nastave iz softvera za raspodelu nastave.

Fajl je spisak zapisa. Svaki zapis nosi nastavnika, predmet, tip nastave i broj
termina. Isti nastavnik i isti predmet se ponavljaju u više zapisa.
"""

import json
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from app.importing.data import AllocationData, CourseData, ImportData, ImportFileError, TeacherData
from app.models import ClassType, TeacherTitle

REPEATERS_MARK = "ponovci"

TITLES = {"nastavnik": TeacherTitle.TEACHER, "saradnik": TeacherTitle.ASSISTANT}
CLASS_TYPES = {"predavanja": ClassType.LECTURE, "vezbe": ClassType.EXERCISE}
MANDATORY = {"obavezan": True, "izborni": False}


class RawTeacher(BaseModel):
    model_config = ConfigDict(extra="ignore")

    id: int
    first_name: str = Field(alias="firstName")
    last_name: str = Field(alias="lastName")
    email: str | None = None
    title: str


class RawSubject(BaseModel):
    model_config = ConfigDict(extra="ignore")

    id: int
    name: str
    study_program: str = Field(alias="studyProgram")
    semester: int
    lecture_hours: int = Field(alias="lectureHours")
    exercise_hours: int = Field(alias="exerciseHours")
    practicum_hours: int | None = Field(default=None, alias="practicumHours")
    mandatory: str
    lecture_sessions: int = Field(alias="lectureSessions")
    exercise_sessions: int = Field(alias="exerciseSessions")


class RawRecord(BaseModel):
    model_config = ConfigDict(extra="ignore")

    id: int
    teacher: RawTeacher
    subject: RawSubject
    class_type: str = Field(alias="classType")
    session_count: int = Field(alias="sessionCount")


def read_json(path: Path):
    """Čita JSON fajl. Baca ImportFileError ako fajl ne postoji ili nije ispravan JSON."""
    try:
        return json.loads(path.read_text(encoding="utf-8-sig"))
    except FileNotFoundError:
        raise ImportFileError([f"Fajl ne postoji: {path}"]) from None
    except json.JSONDecodeError as error:
        raise ImportFileError([f"Fajl nije ispravan JSON: {error}"]) from None


def read_allocation_json(path: Path) -> ImportData:
    """Čita fajl i vraća međuoblik. Baca ImportFileError ako fajl nije ispravan."""
    return parse_allocation(read_json(path))


def parse_allocation(content) -> ImportData:
    if not isinstance(content, list):
        raise ImportFileError(["Očekivan je spisak zapisa o raspodeli."])

    errors: list[str] = []
    teachers: dict[int, TeacherData] = {}
    courses: dict[int, CourseData] = {}
    allocations: list[AllocationData] = []

    for position, item in enumerate(content, start=1):
        try:
            record = RawRecord.model_validate(item)
        except ValidationError as error:
            errors.extend(describe(position, error))
            continue
        where = f"Zapis {position} (id {record.id})"

        title = TITLES.get(record.teacher.title)
        class_type = CLASS_TYPES.get(record.class_type)
        mandatory = MANDATORY.get(record.subject.mandatory)
        if title is None:
            errors.append(f"{where}: nepoznato zvanje „{record.teacher.title}”.")
        if class_type is None:
            errors.append(f"{where}: nepoznat tip nastave „{record.class_type}”.")
        if mandatory is None:
            errors.append(f"{where}: nepoznata vrednost „{record.subject.mandatory}” za obaveznost.")
        if title is None or class_type is None or mandatory is None:
            continue

        teacher = _teacher(record.teacher, title)
        course = _course(record.subject, mandatory)
        if teachers.setdefault(teacher.external_id, teacher) != teacher:
            errors.append(f"{where}: nastavnik {teacher.external_id} je ranije naveden sa drugačijim podacima.")
        if courses.setdefault(course.external_id, course) != course:
            errors.append(f"{where}: predmet {course.external_id} je ranije naveden sa drugačijim podacima.")
        allocations.append(
            AllocationData(
                external_id=record.id,
                teacher_external_id=teacher.external_id,
                course_external_id=course.external_id,
                class_type=class_type,
                session_count=record.session_count,
            )
        )

    if errors:
        raise ImportFileError(errors)
    return ImportData(list(teachers.values()), list(courses.values()), allocations)


def _teacher(raw: RawTeacher, title: TeacherTitle) -> TeacherData:
    return TeacherData(
        external_id=raw.id,
        first_name=_name_case(raw.first_name),
        last_name=_name_case(raw.last_name),
        email=raw.email or None,
        title=title,
    )


def _course(raw: RawSubject, mandatory: bool) -> CourseData:
    # Polje nosi šifre programa razdvojene razmakom, na primer "RN RI SI".
    # Oznaka za ponovce nije studijski program.
    marks = raw.study_program.split()
    return CourseData(
        external_id=raw.id,
        name=raw.name.strip(),
        study_program_codes=tuple(mark for mark in marks if mark != REPEATERS_MARK),
        for_repeaters=REPEATERS_MARK in marks,
        study_semester=raw.semester,
        lecture_hours=raw.lecture_hours,
        exercise_hours=raw.exercise_hours,
        practicum_hours=raw.practicum_hours,
        mandatory=mandatory,
        lecture_sessions=raw.lecture_sessions,
        exercise_sessions=raw.exercise_sessions,
    )


def _name_case(name: str) -> str:
    """Imena u fajlu su velikim slovima. "ANA-MARIJA" postaje "Ana-Marija"."""
    return name.strip().title()


def describe(position: int | None, error: ValidationError) -> list[str]:
    """Greške oblika jednog zapisa, ili celog fajla kad pozicija nije zadata."""
    where = "Fajl" if position is None else f"Zapis {position}"
    messages = []
    for detail in error.errors():
        field_path = ".".join(str(part) for part in detail["loc"])
        problem = "nedostaje" if detail["type"] == "missing" else f"neispravna vrednost ({detail['msg']})"
        messages.append(f"{where}: polje {field_path} {problem}.")
    return messages
