"""Zajednički međuoblik uvoza: ono što čitač formata predaje delu za upis."""

from dataclasses import dataclass, field

from app.models import ClassType, TeacherTitle, Term


# Tipovi učionica koje uvoz sam dodeljuje.
LECTURE_HALL = "amfiteatar"
COMPUTER_ROOM = "računarska učionica"


class ImportFileError(Exception):
    """Fajl ne može da se uveze. Nosi spisak grešaka razumljivih korisniku."""

    def __init__(self, errors: list[str]):
        super().__init__("; ".join(errors))
        self.errors = errors


# Nastavnik i predmet se u međuobliku prepoznaju po external_id. Zapis koji u
# izvornom sistemu nema identifikator dobija od čitača negativan broj, koji se
# ne upisuje u bazu.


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
    # Prazno kad izvor ne kaže da li je predmet obavezan.
    mandatory: bool | None
    lecture_sessions: int
    exercise_sessions: int


@dataclass(frozen=True)
class RoomData:
    name: str
    room_type: str | None


@dataclass(frozen=True)
class GroupData:
    name: str
    study_program_code: str | None
    study_year: int | None


@dataclass(frozen=True)
class SessionData:
    """Čas koji već ima grupe, učionicu i termin."""

    group_names: tuple[str, ...]
    room_name: str
    day: int
    start_slot: int
    duration_slots: int


@dataclass(frozen=True)
class AllocationData:
    external_id: int | None
    teacher_external_id: int
    course_external_id: int
    class_type: ClassType
    session_count: int
    # Kad su časovi navedeni, prave se od njih, a ne od fonda predmeta.
    sessions: tuple[SessionData, ...] | None = None


@dataclass
class ImportData:
    teachers: list[TeacherData] = field(default_factory=list)
    courses: list[CourseData] = field(default_factory=list)
    allocations: list[AllocationData] = field(default_factory=list)
    rooms: list[RoomData] = field(default_factory=list)
    groups: list[GroupData] = field(default_factory=list)
    # Kad je zadat, sve ide u taj semestar. Inače odlučuje semestar studija predmeta.
    term: Term | None = None
    # Naziv verzije rasporeda koja nastaje od časova sa terminom.
    schedule_name: str | None = None
