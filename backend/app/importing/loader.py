"""Provera međuoblika i upis u bazu."""

from collections import defaultdict
from dataclasses import dataclass, field

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.db import Base
from app.importing.data import CourseData, ImportData, ImportFileError
from app.models import (
    Allocation,
    ClassSession,
    ClassType,
    Course,
    Semester,
    StudentGroup,
    StudyProgram,
    Teacher,
    Term,
    User,
)

MIN_DURATION_SLOTS = 1
MAX_DURATION_SLOTS = 4

CLASS_TYPE_NAMES = {ClassType.LECTURE: "predavanja", ClassType.EXERCISE: "vežbi"}


@dataclass
class ImportReport:
    """Šta je uvoz upisao i na šta upozorava."""

    teachers: int = 0
    study_programs: int = 0
    courses: int = 0
    allocations: dict[Term, int] = field(default_factory=dict)
    class_sessions: dict[Term, int] = field(default_factory=dict)
    warnings: list[str] = field(default_factory=list)


def term_of(study_semester: int) -> Term:
    """Neparni semestri studija su u zimskom, parni u letnjem semestru."""
    return Term.WINTER if study_semester % 2 == 1 else Term.SUMMER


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
            external_id=t.external_id,
            first_name=t.first_name,
            last_name=t.last_name,
            email=t.email,
            title=t.title,
        )
        for t in data.teachers
    }
    session.add_all(teachers.values())
    report.teachers = len(teachers)

    program_codes = sorted({code for c in data.courses for code in c.study_program_codes})
    programs = {code: StudyProgram(code=code) for code in program_codes}
    session.add_all(programs.values())
    report.study_programs = len(programs)

    course_data = {c.external_id: c for c in data.courses}
    courses = {
        c.external_id: Course(
            external_id=c.external_id,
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

    # Ponovci se vode kao grupa studenata koja sluša sve časove tog predmeta.
    repeater_groups = {
        c.external_id: StudentGroup(semester=semesters[term_of(c.study_semester)], name=f"{c.name} - ponovci")
        for c in data.courses
        if c.for_repeaters
    }

    report.allocations = dict.fromkeys(Term, 0)
    report.class_sessions = dict.fromkeys(Term, 0)
    for a in data.allocations:
        course = course_data[a.course_external_id]
        term = term_of(course.study_semester)
        teacher = teachers[a.teacher_external_id]
        groups = [repeater_groups[course.external_id]] if course.for_repeaters else []
        allocation = Allocation(
            external_id=a.external_id,
            semester=semesters[term],
            teacher=teacher,
            course=courses[a.course_external_id],
            class_type=a.class_type,
            session_count=a.session_count,
            class_sessions=[
                ClassSession(
                    teacher=teacher,
                    ordinal=ordinal,
                    duration_slots=duration_slots(course, a.class_type),
                    student_groups=list(groups),
                )
                for ordinal in range(1, a.session_count + 1)
            ],
        )
        session.add(allocation)
        report.allocations[term] += 1
        report.class_sessions[term] += a.session_count

    session.flush()
    return report


def _clear(session: Session) -> None:
    """Briše sve podatke osim korisničkih naloga."""
    tables = [name for name in Base.metadata.tables if name != User.__tablename__]
    session.execute(text(f"TRUNCATE {', '.join(tables)} RESTART IDENTITY CASCADE"))
    session.expunge_all()


def _errors(data: ImportData) -> list[str]:
    errors = []
    teacher_ids = {t.external_id for t in data.teachers}
    courses = {c.external_id: c for c in data.courses}

    for course in data.courses:
        if not 1 <= course.study_semester <= 8:
            errors.append(f"Predmet „{course.name}”: semestar {course.study_semester} nije između 1 i 8.")

    for a in data.allocations:
        where = f"Raspodela {a.external_id}"
        if a.teacher_external_id not in teacher_ids:
            errors.append(f"{where}: nastavnik {a.teacher_external_id} ne postoji.")
        course = courses.get(a.course_external_id)
        if course is None:
            errors.append(f"{where}: predmet {a.course_external_id} ne postoji.")
            continue
        if a.session_count < 1:
            errors.append(f"{where} („{course.name}”): broj termina mora biti bar 1.")
        slots = duration_slots(course, a.class_type)
        if not MIN_DURATION_SLOTS <= slots <= MAX_DURATION_SLOTS:
            errors.append(
                f"{where} („{course.name}”): fond {CLASS_TYPE_NAMES[a.class_type]} je {slots}, "
                f"a čas mora da traje {MIN_DURATION_SLOTS} do {MAX_DURATION_SLOTS} časa."
            )
    return errors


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
