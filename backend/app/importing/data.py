"""Zajednički međuoblik uvoza: ono što čitač formata predaje delu za upis."""

from dataclasses import dataclass, field

from app.models import ClassType, TeacherTitle


class ImportFileError(Exception):
    """Fajl ne može da se uveze. Nosi spisak grešaka razumljivih korisniku."""

    def __init__(self, errors: list[str]):
        super().__init__("; ".join(errors))
        self.errors = errors


@dataclass(frozen=True)
class TeacherData:
    external_id: int
    first_name: str
    last_name: str
    email: str | None
    title: TeacherTitle


@dataclass(frozen=True)
class CourseData:
    external_id: int
    name: str
    study_program_codes: tuple[str, ...]
    # Predmet koji slušaju ponovci: studenti koji ga nisu položili prethodne godine.
    for_repeaters: bool
    study_semester: int
    lecture_hours: int
    exercise_hours: int
    practicum_hours: int | None
    mandatory: bool
    lecture_sessions: int
    exercise_sessions: int


@dataclass(frozen=True)
class AllocationData:
    external_id: int
    teacher_external_id: int
    course_external_id: int
    class_type: ClassType
    session_count: int


@dataclass
class ImportData:
    teachers: list[TeacherData] = field(default_factory=list)
    courses: list[CourseData] = field(default_factory=list)
    allocations: list[AllocationData] = field(default_factory=list)
