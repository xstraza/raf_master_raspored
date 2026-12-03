"""Šema baze: migracije prave sve tabele i slažu se sa modelima."""

import datetime

import pytest
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from sqlalchemy import Engine, inspect, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db import Base
from app.models import (
    Allocation,
    ChangeLog,
    ClassSession,
    ClassType,
    Constraint,
    Course,
    GenerationRun,
    GenerationStatus,
    Placement,
    Room,
    ScheduleOrigin,
    ScheduleStatus,
    ScheduleVersion,
    Semester,
    StudentGroup,
    StudyProgram,
    Teacher,
    TeacherTitle,
    Term,
    User,
)


def test_migrations_create_every_table(engine: Engine):
    tables = set(inspect(engine).get_table_names())

    assert tables == set(Base.metadata.tables) | {"alembic_version"}


def test_migrations_match_models(engine: Engine):
    with engine.connect() as connection:
        differences = compare_metadata(MigrationContext.configure(connection), Base.metadata)

    assert differences == []


def make_semester(session: Session) -> Semester:
    semester = Semester(academic_year="2026/27", term=Term.WINTER)
    session.add(semester)
    session.flush()
    return semester


def make_class_session(session: Session, semester: Semester) -> ClassSession:
    teacher = Teacher(external_id=1, first_name="Ana", last_name="Anić", title=TeacherTitle.TEACHER)
    course = Course(external_id=1, name="Baze podataka", study_semester=3, mandatory=True)
    allocation = Allocation(
        semester=semester, teacher=teacher, course=course, class_type=ClassType.LECTURE, session_count=1
    )
    class_session = ClassSession(allocation=allocation, teacher=teacher, ordinal=1, duration_slots=3)
    session.add(class_session)
    session.flush()
    return class_session


def test_every_entity_can_be_stored_and_read(session: Session):
    user = User(email="korisnik@example.com", password_hash="x", full_name="Petar Petrović")
    program = StudyProgram(code="RN", name="Računarske nauke")
    teacher = Teacher(
        external_id=7,
        first_name="Ana",
        last_name="Anić",
        email="ana@example.com",
        title=TeacherTitle.ASSISTANT,
    )
    course = Course(
        external_id=11,
        name="Baze podataka",
        study_semester=3,
        lecture_hours=3,
        exercise_hours=2,
        mandatory=True,
        lecture_sessions=1,
        exercise_sessions=2,
        study_programs=[program],
    )
    room = Room(name="Raf 5", capacity=30, room_type="računarska", equipment=["računari"])
    semester = Semester(academic_year="2026/27", term=Term.WINTER)
    group = StudentGroup(semester=semester, study_program=program, name="201", study_year=2, size=28)
    repeaters = StudentGroup(semester=semester, name="Baze podataka - ponovci")
    allocation = Allocation(
        external_id=5,
        semester=semester,
        teacher=teacher,
        course=course,
        class_type=ClassType.EXERCISE,
        session_count=2,
    )
    first = ClassSession(
        allocation=allocation,
        teacher=teacher,
        ordinal=1,
        duration_slots=2,
        required_room_type="računarska",
        student_groups=[group],
    )
    second = ClassSession(allocation=allocation, teacher=teacher, ordinal=2, duration_slots=2)
    constraint = Constraint(
        semester=semester,
        type="teacher_unavailable",
        parameters={"teacher_id": 1, "slots": [[4, 0], [4, 1]]},
        weight=5,
        is_hard=True,
    )
    version = ScheduleVersion(semester=semester, name="Prvi nacrt", origin=ScheduleOrigin.MANUAL, creator=user)
    placement = Placement(schedule_version=version, class_session=first, room=room, day=0, start_slot=2, locked=True)
    run = GenerationRun(semester=semester, requester=user, settings={"time_limit_seconds": 60})
    log = ChangeLog(user=user, entity="placement", action="move", details={"from": [0, 1], "to": [0, 2]})
    session.add_all([repeaters, second, constraint, placement, run, log])
    session.flush()
    session.expire_all()

    stored_course = session.scalars(select(Course)).one()
    assert stored_course.name == "Baze podataka"
    assert [p.code for p in stored_course.study_programs] == ["RN"]
    assert stored_course.practicum_hours is None

    stored_teacher = session.scalars(select(Teacher)).one()
    assert stored_teacher.title is TeacherTitle.ASSISTANT

    stored_room = session.scalars(select(Room)).one()
    assert stored_room.equipment == ["računari"]

    stored_semester = session.scalars(select(Semester)).one()
    assert stored_semester.days == [0, 1, 2, 3, 4]
    assert stored_semester.first_slot_start == datetime.time(9, 15)
    assert stored_semester.slots_per_day == 12
    assert stored_semester.slot_minutes == 60
    assert {g.name for g in stored_semester.student_groups} == {"201", "Baze podataka - ponovci"}

    stored_allocation = session.scalars(select(Allocation)).one()
    assert stored_allocation.class_type is ClassType.EXERCISE
    assert [s.ordinal for s in stored_allocation.class_sessions] == [1, 2]
    assert [g.name for g in stored_allocation.class_sessions[0].student_groups] == ["201"]
    assert stored_allocation.class_sessions[1].required_equipment == []

    stored_constraint = session.scalars(select(Constraint)).one()
    assert stored_constraint.parameters == {"teacher_id": 1, "slots": [[4, 0], [4, 1]]}
    assert stored_constraint.is_hard is True

    stored_version = session.scalars(select(ScheduleVersion)).one()
    assert stored_version.status is ScheduleStatus.DRAFT
    assert stored_version.creator.email == "korisnik@example.com"
    assert stored_version.created_at is not None

    stored_placement = session.scalars(select(Placement)).one()
    assert (stored_placement.day, stored_placement.start_slot, stored_placement.locked) == (0, 2, True)
    assert stored_placement.room.name == "Raf 5"
    assert stored_placement.class_session.duration_slots == 2

    stored_run = session.scalars(select(GenerationRun)).one()
    assert stored_run.status is GenerationStatus.QUEUED
    assert stored_run.settings == {"time_limit_seconds": 60}
    assert stored_run.schedule_version is None

    stored_log = session.scalars(select(ChangeLog)).one()
    assert stored_log.details == {"from": [0, 1], "to": [0, 2]}
    assert stored_log.at is not None


def test_semester_is_unique_per_academic_year_and_term(session: Session):
    make_semester(session)
    session.add(Semester(academic_year="2026/27", term=Term.WINTER))

    with pytest.raises(IntegrityError):
        session.flush()


def test_class_session_duration_must_be_one_to_four_slots(session: Session):
    class_session = make_class_session(session, make_semester(session))
    class_session.duration_slots = 5

    with pytest.raises(IntegrityError):
        session.flush()


def test_class_session_is_placed_at_most_once_per_version(session: Session):
    semester = make_semester(session)
    class_session = make_class_session(session, semester)
    room = Room(name="Raf 1")
    version = ScheduleVersion(semester=semester, name="Nacrt", origin=ScheduleOrigin.MANUAL)
    session.add_all(
        [
            Placement(schedule_version=version, class_session=class_session, room=room, day=0, start_slot=0),
            Placement(schedule_version=version, class_session=class_session, room=room, day=1, start_slot=0),
        ]
    )

    with pytest.raises(IntegrityError):
        session.flush()


def test_semester_has_at_most_one_final_version(session: Session):
    semester = make_semester(session)
    session.add_all(
        [
            ScheduleVersion(semester=semester, name="A", origin=ScheduleOrigin.MANUAL, status=ScheduleStatus.FINAL),
            ScheduleVersion(semester=semester, name="B", origin=ScheduleOrigin.MANUAL, status=ScheduleStatus.FINAL),
        ]
    )

    with pytest.raises(IntegrityError):
        session.flush()


def test_deleting_semester_removes_its_data(session: Session):
    semester = make_semester(session)
    make_class_session(session, semester)
    session.add(Constraint(semester=semester, type="minimize_gaps"))
    session.flush()

    session.delete(semester)
    session.flush()

    assert session.scalars(select(Allocation)).all() == []
    assert session.scalars(select(ClassSession)).all() == []
    assert session.scalars(select(Constraint)).all() == []
    assert len(session.scalars(select(Teacher)).all()) == 1
    assert len(session.scalars(select(Course)).all()) == 1
