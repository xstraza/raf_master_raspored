"""Provera međuoblika i upis u bazu."""

from collections import defaultdict
from dataclasses import dataclass, field

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.db import Base
from app.importing.data import COMPUTER_ROOM, LECTURE_HALL, CourseData, ImportData, ImportFileError, SessionData
from app.models import (
    Allocation,
    ChangeLog,
    ClassSession,
    ClassType,
    Course,
    Placement,
    Room,
    ScheduleOrigin,
    ScheduleStatus,
    ScheduleVersion,
    Semester,
    StudentGroup,
    StudyProgram,
    Teacher,
    Term,
    User,
)

MIN_DURATION_SLOTS = 1
MAX_DURATION_SLOTS = 4
# Mreža termina novog semestra: radni dani i broj slotova dnevno.
DAYS = range(5)
SLOTS_PER_DAY = 12
DEFAULT_SCHEDULE_NAME = "Uvezeni raspored"

CLASS_TYPE_NAMES = {ClassType.LECTURE: "predavanja", ClassType.EXERCISE: "vežbi"}

# Dok fakultet ne dostavi broj studenata, kapacitet se meri u grupama: svaka grupa ima veličinu 1.
GROUP_SIZE = 1
MIN_ROOM_CAPACITY = 1
# Tip učionice koji traži čas bez termina u postojećem rasporedu.
DEFAULT_ROOM_TYPES = {ClassType.LECTURE: LECTURE_HALL, ClassType.EXERCISE: COMPUTER_ROOM}


@dataclass
class ImportReport:
    """Šta je uvoz upisao i na šta upozorava."""

    teachers: int = 0
    study_programs: int = 0
    courses: int = 0
    allocations: dict[Term, int] = field(default_factory=dict)
    class_sessions: dict[Term, int] = field(default_factory=dict)
    rooms: int = 0
    student_groups: int = 0
    placements: int = 0
    warnings: list[str] = field(default_factory=list)


def term_of(study_semester: int) -> Term:
    """Neparni semestri studija su u zimskom, parni u letnjem semestru."""
    return Term.WINTER if study_semester % 2 == 1 else Term.SUMMER


def stored_id(external_id: int | None) -> int | None:
    """Negativan broj je oznaka čitača za zapis bez identifikatora u izvoru."""
    return external_id if external_id is not None and external_id > 0 else None


def duration_slots(course: CourseData, class_type: ClassType) -> int:
    """Trajanje jednog časa je nedeljni fond predmeta za taj tip nastave."""
    return course.lecture_hours if class_type is ClassType.LECTURE else course.exercise_hours


def load(session: Session, data: ImportData, academic_year: str) -> ImportReport:
    """Briše postojeće podatke i upisuje nove. Ne potvrđuje transakciju.

    Baca ImportFileError ako podaci ne mogu da se upišu, i tada ništa ne menja.
    """
    errors = _errors(data)
    if errors:
        raise ImportFileError(errors)

    report = ImportReport(warnings=_warnings(data))
    _clear(session)

    semesters = {term: Semester(academic_year=academic_year, term=term) for term in Term}
    session.add_all(semesters.values())

    teachers = {
        t.external_id: Teacher(
            external_id=stored_id(t.external_id),
            first_name=t.first_name,
            last_name=t.last_name,
            email=t.email,
            title=t.title,
        )
        for t in data.teachers
    }
    session.add_all(teachers.values())
    report.teachers = len(teachers)

    program_codes = sorted(
        {code for c in data.courses for code in c.study_program_codes}
        | {g.study_program_code for g in data.groups if g.study_program_code}
    )
    programs = {code: StudyProgram(code=code) for code in program_codes}
    session.add_all(programs.values())
    report.study_programs = len(programs)

    course_data = {c.external_id: c for c in data.courses}
    courses = {
        c.external_id: Course(
            external_id=stored_id(c.external_id),
            name=c.name,
            study_semester=c.study_semester,
            lecture_hours=c.lecture_hours,
            exercise_hours=c.exercise_hours,
            practicum_hours=c.practicum_hours,
            mandatory=c.mandatory,
            lecture_sessions=c.lecture_sessions,
            exercise_sessions=c.exercise_sessions,
            study_programs=[programs[code] for code in c.study_program_codes],
        )
        for c in data.courses
    }
    session.add_all(courses.values())
    report.courses = len(courses)

    def term_for(course: CourseData) -> Term:
        return data.term or term_of(course.study_semester)

    rooms = {r.name: Room(name=r.name, room_type=r.room_type, capacity=MIN_ROOM_CAPACITY) for r in data.rooms}
    session.add_all(rooms.values())
    report.rooms = len(rooms)

    group_semester = semesters[data.term or Term.WINTER]
    groups = {
        g.name: StudentGroup(
            semester=group_semester,
            name=g.name,
            study_program=programs[g.study_program_code] if g.study_program_code else None,
            study_year=g.study_year,
            size=GROUP_SIZE,
        )
        for g in data.groups
    }
    session.add_all(groups.values())
    report.student_groups = len(groups)

    # Ponovci se vode kao grupa studenata koja sluša sve časove tog predmeta.
    repeater_groups = {
        c.external_id: StudentGroup(semester=semesters[term_for(c)], name=f"{c.name} - ponovci", size=GROUP_SIZE)
        for c in data.courses
        if c.for_repeaters
    }

    report.allocations = dict.fromkeys(Term, 0)
    report.class_sessions = dict.fromkeys(Term, 0)
    placements: list[Placement] = []
    for a in data.allocations:
        course = course_data[a.course_external_id]
        term = term_for(course)
        teacher = teachers[a.teacher_external_id]
        repeaters = [repeater_groups[course.external_id]] if course.for_repeaters else []
        if a.sessions is None:
            class_sessions = [
                ClassSession(
                    teacher=teacher,
                    ordinal=ordinal,
                    duration_slots=duration_slots(course, a.class_type),
                    required_room_type=DEFAULT_ROOM_TYPES.get(a.class_type),
                    student_groups=list(repeaters),
                )
                for ordinal in range(1, a.session_count + 1)
            ]
        else:
            class_sessions = []
            for ordinal, s in enumerate(a.sessions, start=1):
                room = rooms[s.room_name]
                # Čas traži tip učionice u kojoj je sada, a učionica prima bar onoliko grupa koliko je već imala.
                class_session = ClassSession(
                    teacher=teacher,
                    ordinal=ordinal,
                    duration_slots=s.duration_slots,
                    required_room_type=room.room_type or DEFAULT_ROOM_TYPES.get(a.class_type),
                    student_groups=repeaters + [groups[name] for name in dict.fromkeys(s.group_names)],
                )
                room.capacity = max(room.capacity, sum(group.size for group in class_session.student_groups))
                class_sessions.append(class_session)
                placements.append(
                    Placement(class_session=class_session, room=room, day=s.day, start_slot=s.start_slot)
                )
        session.add(
            Allocation(
                external_id=a.external_id,
                semester=semesters[term],
                teacher=teacher,
                course=courses[a.course_external_id],
                class_type=a.class_type,
                session_count=len(class_sessions),
                class_sessions=class_sessions,
            )
        )
        report.allocations[term] += 1
        report.class_sessions[term] += len(class_sessions)

    if placements:
        # Časovi sa terminom čine gotov raspored, pa nastaje njegova konačna verzija.
        session.add(
            ScheduleVersion(
                semester=group_semester,
                name=data.schedule_name or DEFAULT_SCHEDULE_NAME,
                status=ScheduleStatus.FINAL,
                origin=ScheduleOrigin.MANUAL,
                placements=placements,
            )
        )
    report.placements = len(placements)

    session.flush()
    return report


def _clear(session: Session) -> None:
    """Briše sve podatke osim korisničkih naloga i evidencije izmena."""
    kept = {User.__tablename__, ChangeLog.__tablename__}
    tables = [name for name in Base.metadata.tables if name not in kept]
    session.execute(text(f"TRUNCATE {', '.join(tables)} RESTART IDENTITY CASCADE"))
    session.expunge_all()


def _errors(data: ImportData) -> list[str]:
    errors = []
    teacher_ids = {t.external_id for t in data.teachers}
    courses = {c.external_id: c for c in data.courses}

    for course in data.courses:
        if not 1 <= course.study_semester <= 8:
            errors.append(f"Predmet „{course.name}”: semestar {course.study_semester} nije između 1 i 8.")

    room_names = {r.name for r in data.rooms}
    group_names = {g.name for g in data.groups}

    for a in data.allocations:
        where = "Raspodela" if a.external_id is None else f"Raspodela {a.external_id}"
        if a.teacher_external_id not in teacher_ids:
            errors.append(f"{where}: nastavnik {a.teacher_external_id} ne postoji.")
        course = courses.get(a.course_external_id)
        if course is None:
            errors.append(f"{where}: predmet {a.course_external_id} ne postoji.")
            continue
        where = f"{where} („{course.name}”)"
        if a.session_count < 1:
            errors.append(f"{where}: broj termina mora biti bar 1.")
        if a.sessions is not None:
            errors.extend(f"{where}: {problem}" for s in a.sessions for problem in _session_problems(s, room_names, group_names))
            continue
        slots = duration_slots(course, a.class_type)
        if not MIN_DURATION_SLOTS <= slots <= MAX_DURATION_SLOTS:
            errors.append(
                f"{where}: fond {CLASS_TYPE_NAMES[a.class_type]} je {slots}, "
                f"a čas mora da traje {MIN_DURATION_SLOTS} do {MAX_DURATION_SLOTS} časa."
            )
    return errors


def _session_problems(s: SessionData, room_names: set[str], group_names: set[str]) -> list[str]:
    problems = []
    if s.room_name not in room_names:
        problems.append(f"učionica „{s.room_name}” ne postoji.")
    problems.extend(f"grupa „{name}” ne postoji." for name in s.group_names if name not in group_names)
    if s.day not in DAYS:
        problems.append(f"dan {s.day} nije radni dan.")
    if not MIN_DURATION_SLOTS <= s.duration_slots <= MAX_DURATION_SLOTS:
        problems.append(
            f"čas traje {s.duration_slots}, a mora da traje {MIN_DURATION_SLOTS} do {MAX_DURATION_SLOTS} časa."
        )
    elif s.start_slot < 0 or s.start_slot + s.duration_slots > SLOTS_PER_DAY:
        problems.append(f"termin izlazi iz mreže od {SLOTS_PER_DAY} slotova dnevno.")
    return problems


def _warnings(data: ImportData) -> list[str]:
    """Nedoslednosti koje ne sprečavaju uvoz."""
    warnings = []
    allocated: dict[tuple[int, ClassType], int] = defaultdict(int)
    for a in data.allocations:
        allocated[(a.course_external_id, a.class_type)] += a.session_count

    for course in data.courses:
        declared = {ClassType.LECTURE: course.lecture_sessions, ClassType.EXERCISE: course.exercise_sessions}
        for class_type, expected in declared.items():
            actual = allocated[(course.external_id, class_type)]
            if actual != expected:
                warnings.append(
                    f"Predmet „{course.name}” (id {course.external_id}): raspodeljeno je {actual} termina "
                    f"{CLASS_TYPE_NAMES[class_type]}, a na predmetu je navedeno {expected}."
                )
    return warnings
