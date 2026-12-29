"""Provera međuoblika i upis u bazu."""

from dataclasses import replace
from pathlib import Path

import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.importing.data import AllocationData, ImportData, ImportFileError
from app.importing.json_reader import read_allocation_json
from app.importing.loader import load
from app.models import (
    Allocation,
    ClassSession,
    ClassType,
    Course,
    Room,
    Semester,
    StudentGroup,
    StudyProgram,
    Teacher,
    Term,
    User,
)

SAMPLE = Path(__file__).parent / "data" / "raspodela_primer.json"
YEAR = "2026/27"


@pytest.fixture
def data() -> ImportData:
    return read_allocation_json(SAMPLE)


def count(session: Session, model) -> int:
    return session.scalar(select(func.count()).select_from(model))


def course(session: Session, external_id: int) -> Course:
    return session.scalars(select(Course).where(Course.external_id == external_id)).one()


def allocations_of(session: Session, course_external_id: int) -> list[Allocation]:
    return list(
        session.scalars(
            select(Allocation).join(Course).where(Course.external_id == course_external_id).order_by(Allocation.external_id)
        )
    )


def test_report_counts_what_was_written(session: Session, data: ImportData):
    report = load(session, data, YEAR)

    assert (report.teachers, report.study_programs, report.courses) == (4, 4, 5)
    assert report.allocations == {Term.WINTER: 9, Term.SUMMER: 2}
    assert report.class_sessions == {Term.WINTER: 10, Term.SUMMER: 3}
    assert count(session, Teacher) == 4
    assert count(session, StudyProgram) == 4
    assert count(session, Course) == 5
    assert count(session, Allocation) == 11
    assert count(session, ClassSession) == 13


def test_creates_winter_and_summer_semester_of_the_year(session: Session, data: ImportData):
    load(session, data, YEAR)

    semesters = session.scalars(select(Semester)).all()

    assert {(s.academic_year, s.term) for s in semesters} == {(YEAR, Term.WINTER), (YEAR, Term.SUMMER)}


def test_odd_study_semesters_go_to_winter_and_even_to_summer(session: Session, data: ImportData):
    load(session, data, YEAR)

    study_semesters = {term: set() for term in Term}
    for allocation in session.scalars(select(Allocation)):
        study_semesters[allocation.semester.term].add(allocation.course.study_semester)

    assert study_semesters == {Term.WINTER: {1, 5}, Term.SUMMER: {4}}


def test_allocation_is_expanded_into_its_class_sessions(session: Session, data: ImportData):
    load(session, data, YEAR)

    lecture, exercises, more_exercises = allocations_of(session, 10)

    assert [s.ordinal for s in lecture.class_sessions] == [1]
    assert [s.ordinal for s in exercises.class_sessions] == [1, 2]
    assert [s.ordinal for s in more_exercises.class_sessions] == [1]
    assert all(s.teacher is exercises.teacher for s in exercises.class_sessions)


def test_class_session_lasts_as_long_as_weekly_hours_for_its_type(session: Session, data: ImportData):
    load(session, data, YEAR)

    lecture, exercises, _ = allocations_of(session, 10)

    assert lecture.class_type is ClassType.LECTURE
    assert [s.duration_slots for s in lecture.class_sessions] == [3]
    assert exercises.class_type is ClassType.EXERCISE
    assert [s.duration_slots for s in exercises.class_sessions] == [2, 2]


def test_source_identifiers_are_kept(session: Session, data: ImportData):
    load(session, data, YEAR)

    assert set(session.scalars(select(Teacher.external_id))) == {1, 2, 3, 4}
    assert set(session.scalars(select(Course.external_id))) == {10, 11, 12, 13, 14}
    assert set(session.scalars(select(Allocation.external_id))) == set(range(1, 12))


def test_course_belongs_to_all_its_study_programs(session: Session, data: ImportData):
    load(session, data, YEAR)

    assert sorted(p.code for p in course(session, 11).study_programs) == ["RI", "RN", "SI"]
    assert sorted(session.scalars(select(StudyProgram.code))) == ["RI", "RN", "S", "SI"]


def test_repeaters_become_a_student_group_not_a_study_program(session: Session, data: ImportData):
    load(session, data, YEAR)

    assert course(session, 13).study_programs == []
    group = session.scalars(select(StudentGroup)).one()
    assert group.name == "Algebra - ponovci"
    assert group.study_program is None
    assert group.semester.term is Term.WINTER
    sessions = [s for a in allocations_of(session, 13) for s in a.class_sessions]
    assert len(sessions) == 2
    assert all(s.student_groups == [group] for s in sessions)


def test_other_class_sessions_have_no_groups_yet(session: Session, data: ImportData):
    load(session, data, YEAR)

    sessions = [s for a in allocations_of(session, 10) for s in a.class_sessions]

    assert all(s.student_groups == [] for s in sessions)


def test_class_session_without_a_schedule_requires_a_room_by_its_class_type(session: Session, data: ImportData):
    load(session, data, YEAR)

    required = {
        (s.allocation.class_type, s.required_room_type) for s in session.scalars(select(ClassSession))
    }
    assert required == {(ClassType.LECTURE, "amfiteatar"), (ClassType.EXERCISE, "računarska učionica")}


def test_repeaters_group_has_the_size_of_one_group(session: Session, data: ImportData):
    load(session, data, YEAR)

    assert {group.size for group in session.scalars(select(StudentGroup))} == {1}


def test_session_count_mismatch_is_a_warning_not_an_error(session: Session, data: ImportData):
    report = load(session, data, YEAR)

    assert report.warnings == [
        "Predmet „Baze podataka” (id 11): raspodeljeno je 2 termina vežbi, a na predmetu je navedeno 3."
    ]
    assert len(allocations_of(session, 11)) == 2


def test_import_replaces_previous_data(session: Session, data: ImportData):
    load(session, data, YEAR)
    session.add(Room(name="Raf 1"))
    session.flush()

    load(session, data, "2027/28")

    assert count(session, Teacher) == 4
    assert count(session, ClassSession) == 13
    assert count(session, Room) == 0
    assert set(session.scalars(select(Semester.academic_year))) == {"2027/28"}


def test_import_keeps_user_accounts(session: Session, data: ImportData):
    session.add(User(email="korisnik@example.com", password_hash="x", full_name="Petar Petrović"))
    session.flush()

    load(session, data, YEAR)

    assert count(session, User) == 1


def errors_after(session: Session, data: ImportData) -> list[str]:
    session.add(Room(name="Postojeća"))
    session.flush()
    with pytest.raises(ImportFileError) as raised:
        load(session, data, YEAR)
    assert count(session, Room) == 1, "neuspeo uvoz ne sme da obriše postojeće podatke"
    return raised.value.errors


def test_allocation_for_unknown_teacher_or_course_is_an_error(session: Session, data: ImportData):
    data.allocations.append(AllocationData(99, teacher_external_id=404, course_external_id=405, class_type=ClassType.LECTURE, session_count=1))

    assert errors_after(session, data) == [
        "Raspodela 99: nastavnik 404 ne postoji.",
        "Raspodela 99: predmet 405 ne postoji.",
    ]


def test_allocation_without_sessions_is_an_error(session: Session, data: ImportData):
    data.allocations[0] = replace(data.allocations[0], session_count=0)

    assert errors_after(session, data) == ["Raspodela 1 („Uvod u programiranje”): broj termina mora biti bar 1."]


@pytest.mark.parametrize("hours", [0, 5])
def test_class_that_cannot_last_one_to_four_slots_is_an_error(session: Session, data: ImportData, hours: int):
    data.courses[0] = replace(data.courses[0], lecture_hours=hours)

    errors = errors_after(session, data)

    assert errors == [
        f"Raspodela 1 („Uvod u programiranje”): fond predavanja je {hours}, a čas mora da traje 1 do 4 časa."
    ]


def test_study_semester_outside_one_to_eight_is_an_error(session: Session, data: ImportData):
    data.courses[0] = replace(data.courses[0], study_semester=9)

    assert errors_after(session, data) == ["Predmet „Uvod u programiranje”: semestar 9 nije između 1 i 8."]


def test_repeaters_group_fits_the_longest_course_name(session: Session, data: ImportData):
    long_name = "P" * 255
    position = next(i for i, c in enumerate(data.courses) if c.for_repeaters)
    data.courses[position] = replace(data.courses[position], name=long_name)

    load(session, data, YEAR)

    assert session.scalars(select(StudentGroup.name)).one() == f"{long_name} - ponovci"
