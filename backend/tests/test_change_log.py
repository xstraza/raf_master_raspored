"""Evidencija izmena (OWASP A09, rizik R16 iz docs/bezbednost.md): šta se beleži, šta ne sme da se zabeleži i pregled."""

from pathlib import Path

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import audit
from app.importing.__main__ import main
from app.importing.convert import convert
from app.importing.loader import load
from app.importing.schedule_reader import parse_schedule
from app.models import ChangeLog, Placement, Semester, Teacher, Term, User
from tests.test_schedule_import import RECORDS, ROWS, YEAR

SAMPLE = Path(__file__).parent / "data" / "raspodela_primer.json"

NEW_TEACHER = {"first_name": "Nikola", "last_name": "Nikolic", "email": "nnikolic@example.edu", "title": "teacher"}
NEW_COURSE = {
    "name": "Operativni sistemi",
    "study_semester": 3,
    "lecture_hours": 2,
    "exercise_hours": 2,
    "practicum_hours": None,
    "mandatory": True,
    "lecture_sessions": 1,
    "exercise_sessions": 2,
}


@pytest.fixture
def scheduled(session: Session) -> Semester:
    """Zimski semestar sa konačnom verzijom iz uvezenog rasporeda."""
    load(session, parse_schedule(convert(ROWS, RECORDS)[0]), YEAR)
    return session.scalars(select(Semester).where(Semester.term == Term.WINTER)).one()


@pytest.fixture
def user(session: Session) -> User:
    user = User(email="admin@example.edu", password_hash="x", full_name="Ana Administrator")
    session.add(user)
    session.flush()
    return user


def logs(session: Session, entity: str | None = None) -> list[ChangeLog]:
    query = select(ChangeLog).order_by(ChangeLog.id)
    if entity is not None:
        query = query.where(ChangeLog.entity == entity)
    return list(session.scalars(query))


def last(session: Session, entity: str) -> ChangeLog:
    return logs(session, entity)[-1]


# Zapis


def test_record_carries_the_user_of_the_session(session, user):
    session.info[audit.USER_ID] = user.id

    audit.record(session, "room", 1, "create", {"name": "U1"}, subject="U1")
    session.flush()

    log = last(session, "room")
    assert (log.user_id, log.user.full_name) == (user.id, "Ana Administrator")
    assert log.at is not None


def test_record_without_a_user_has_none(session):
    audit.record(session, "room", 1, "create", {"name": "U1"})
    session.flush()

    assert last(session, "room").user_id is None


@pytest.mark.parametrize(
    "key", ["password", "password_hash", "access_token", "id_token", "refresh_token", "Cookie", "client_secret", "Authorization"]
)
def test_secrets_never_reach_the_log(session, key):
    details = {key: "tajna-vrednost", "from": {key: "tajna-vrednost"}, "items": [{key: "tajna-vrednost"}], "name": "U1"}

    audit.record(session, "room", 1, "update", details)
    session.flush()

    stored = last(session, "room").details
    assert "tajna-vrednost" not in str(stored)
    assert stored["name"] == "U1"
    assert stored[key] == stored["from"][key] == stored["items"][0][key] == audit.REMOVED


def test_long_subject_is_cut_to_fit(session):
    audit.record(session, "room", 1, "create", subject="x" * 400)
    session.flush()

    assert len(last(session, "room").subject) == 255


# Raspored


def test_move_is_logged_with_the_class_and_the_semester(client, session, scheduled):
    placement = session.scalars(select(Placement).where(Placement.day == 4, Placement.start_slot == 10)).one()
    course = placement.class_session.allocation.course.name

    response = client.patch(f"/api/placements/{placement.id}", json={"day": 0, "start_slot": 5})

    assert response.status_code == 200
    log = last(session, "placement")
    assert log.subject.startswith(f"{course}, ")
    assert log.subject.endswith(placement.class_session.teacher.last_name)
    assert (log.academic_year, log.term) == (YEAR, Term.WINTER)


def test_refused_move_is_not_logged(client, session, scheduled):
    placement = session.scalars(select(Placement).order_by(Placement.id)).first()

    response = client.patch(f"/api/placements/{placement.id}", json={"day": 6, "start_slot": 0})

    assert response.status_code == 422
    assert logs(session, "placement") == []


def test_semester_start_is_logged_with_the_semester(client, session, scheduled):
    dates = {"start_date": "2026-10-05", "end_date": "2027-01-15"}

    assert client.post(f"/api/semesters/{scheduled.id}/start", json=dates).status_code == 200

    log = last(session, "semester")
    assert (log.action, log.academic_year, log.term, log.details) == ("start", YEAR, Term.WINTER, dates)


# Matični podaci


@pytest.mark.usefixtures("imported")
def test_teacher_is_logged_without_email(client, session):
    created = client.post("/api/teachers", json=NEW_TEACHER).json()
    client.patch(f"/api/teachers/{created['id']}", json={"last_name": "Nikolic-Peric", "email": "np@example.edu"})
    client.delete(f"/api/teachers/{created['id']}")

    create, update, delete = logs(session, "teacher")
    assert (create.action, create.entity_id, create.subject) == ("create", created["id"], "Nikola Nikolic")
    assert create.details == {"first_name": "Nikola", "last_name": "Nikolic", "title": "teacher"}
    assert (update.action, update.subject) == ("update", "Nikola Nikolic-Peric")
    assert update.details == {
        "from": {"last_name": "Nikolic"},
        "to": {"last_name": "Nikolic-Peric"},
        "email_changed": True,
    }
    assert (delete.action, delete.subject) == ("delete", "Nikola Nikolic-Peric")
    assert "example.edu" not in str([log.details for log in (create, update, delete)])
    assert create.academic_year is None


@pytest.mark.usefixtures("imported")
def test_update_that_changes_nothing_is_not_logged(client, session):
    teacher = session.scalars(select(Teacher).where(Teacher.last_name == "Petrovic")).one()

    response = client.patch(f"/api/teachers/{teacher.id}", json={"last_name": "Petrovic", "email": teacher.email})

    assert response.status_code == 200
    assert logs(session, "teacher") == []


@pytest.mark.usefixtures("imported")
def test_refused_change_is_not_logged(client, session):
    client.post("/api/teachers", json=NEW_TEACHER)

    assert client.post("/api/teachers", json=NEW_TEACHER).status_code == 409
    assert client.post("/api/teachers", json={"first_name": "Nikola"}).status_code == 422

    assert len(logs(session, "teacher")) == 1


def test_room_is_logged(client, session):
    created = client.post("/api/rooms", json={"name": "U1", "capacity": 40, "equipment": ["projektor"]}).json()
    client.patch(f"/api/rooms/{created['id']}", json={"capacity": 60})
    client.delete(f"/api/rooms/{created['id']}")

    create, update, delete = logs(session, "room")
    assert create.details == {"name": "U1", "capacity": 40, "room_type": None, "equipment": ["projektor"]}
    assert update.details == {"from": {"capacity": 40}, "to": {"capacity": 60}}
    assert (delete.action, delete.subject, delete.details["capacity"]) == ("delete", "U1", 60)


def test_study_program_is_logged(client, session):
    created = client.post("/api/study-programs", json={"code": "IT", "name": "Informacione tehnologije"}).json()
    client.patch(f"/api/study-programs/{created['id']}", json={"code": "ITM"})
    client.delete(f"/api/study-programs/{created['id']}")

    create, update, delete = logs(session, "study_program")
    assert (create.subject, create.details) == ("IT", {"code": "IT", "name": "Informacione tehnologije"})
    assert update.details == {"from": {"code": "IT"}, "to": {"code": "ITM"}}
    assert delete.details == {"code": "ITM", "name": "Informacione tehnologije", "removed_from_courses": 0}


@pytest.mark.usefixtures("imported")
def test_course_is_logged_with_program_codes(client, session):
    programs = {p["code"]: p["id"] for p in client.get("/api/study-programs").json()}
    body = {**NEW_COURSE, "study_program_ids": [programs["RN"]]}

    created = client.post("/api/courses", json=body).json()
    client.patch(f"/api/courses/{created['id']}", json={"study_program_ids": [programs["RN"], programs["RI"]]})
    client.delete(f"/api/courses/{created['id']}")

    create, update, delete = logs(session, "course")
    assert create.details == {**NEW_COURSE, "study_programs": ["RN"]}
    assert update.details == {"from": {"study_programs": ["RN"]}, "to": {"study_programs": ["RI", "RN"]}}
    assert (delete.action, delete.subject) == ("delete", "Operativni sistemi")


@pytest.mark.usefixtures("imported")
def test_student_group_is_logged_in_its_semester(client, session):
    semester = session.scalars(select(Semester).where(Semester.term == Term.SUMMER)).one()
    programs = {p["code"]: p["id"] for p in client.get("/api/study-programs").json()}
    url = f"/api/semesters/{semester.id}/student-groups"

    created = client.post(url, json={"name": "101", "study_program_id": programs["RN"], "study_year": 1}).json()
    client.patch(f"/api/student-groups/{created['id']}", json={"study_program_id": programs["RI"], "size": 25})
    client.delete(f"/api/student-groups/{created['id']}")

    create, update, delete = logs(session, "student_group")
    assert create.details == {"name": "101", "study_program": "RN", "study_year": 1, "size": None}
    assert update.details == {"from": {"study_program": "RN", "size": None}, "to": {"study_program": "RI", "size": 25}}
    assert delete.details["removed_from_class_sessions"] == 0
    assert {(log.academic_year, log.term) for log in (create, update, delete)} == {(semester.academic_year, Term.SUMMER)}


# Uvoz


class _Unclosed:
    def __init__(self, session: Session):
        self.session = session

    def __enter__(self) -> Session:
        return self.session

    def __exit__(self, *exc) -> None:
        return None


def test_import_is_logged_and_keeps_earlier_records(client, session, capsys):
    client.post("/api/rooms", json={"name": "U1"})

    assert main([str(SAMPLE), "--academic-year", "2026/27"], lambda: _Unclosed(session)) == 0

    room, imported = logs(session)
    assert (room.entity, room.subject) == ("room", "U1")
    assert (imported.entity, imported.action, imported.subject) == ("import", "import", SAMPLE.name)
    assert imported.details["academic_year"] == "2026/27"
    assert (imported.details["teachers"], imported.details["courses"], imported.details["forced"]) == (4, 5, False)
    assert client.get("/api/rooms").json() == []


def test_failed_import_is_not_logged(session, tmp_path, capsys):
    path = tmp_path / "raspodela.json"
    path.write_text("[{}]", encoding="utf-8")

    assert main([str(path), "--academic-year", "2026/27"], lambda: _Unclosed(session)) == 1

    assert logs(session) == []


# Pregled


def test_records_are_listed_newest_first_with_the_user(client, session, user):
    client.post("/api/rooms", json={"name": "U1"})
    session.info[audit.USER_ID] = user.id
    client.post("/api/rooms", json={"name": "U2"})

    listed = client.get("/api/change-logs").json()

    assert [(log["subject"], log["user"]) for log in listed] == [("U2", "Ana Administrator"), ("U1", None)]
    assert set(listed[0]) == {"id", "at", "user", "entity", "action", "subject", "academic_year", "term", "details"}
    assert (listed[0]["entity"], listed[0]["action"], listed[0]["details"]["name"]) == ("room", "create", "U2")


def test_records_are_filtered_by_semester_and_entity(client, session, scheduled):
    summer = session.scalars(select(Semester).where(Semester.term == Term.SUMMER)).one()
    client.post("/api/rooms", json={"name": "Nova"})
    client.post(f"/api/semesters/{scheduled.id}/student-groups", json={"name": "Zimska"})
    client.post(f"/api/semesters/{summer.id}/student-groups", json={"name": "Letnja"})

    def subjects(**params) -> list[str]:
        return [log["subject"] for log in client.get("/api/change-logs", params=params).json()]

    assert subjects() == ["Letnja", "Zimska", "Nova"]
    assert subjects(semester_id=scheduled.id) == ["Zimska"]
    assert subjects(semester_id=summer.id) == ["Letnja"]
    assert subjects(entity="room") == ["Nova"]
    assert subjects(entity=["room", "student_group"], semester_id=summer.id) == ["Letnja"]
    assert subjects(entity="teacher") == []


def test_records_are_read_page_by_page(client):
    for number in range(5):
        client.post("/api/rooms", json={"name": f"U{number}"})

    first = client.get("/api/change-logs", params={"limit": 2}).json()
    second = client.get("/api/change-logs", params={"limit": 2, "before": first[-1]["id"]}).json()
    rest = client.get("/api/change-logs", params={"limit": 2, "before": second[-1]["id"]}).json()

    assert [log["subject"] for log in first + second + rest] == ["U4", "U3", "U2", "U1", "U0"]


@pytest.mark.parametrize("params", [{"limit": 0}, {"limit": 501}, {"before": 0}, {"semester_id": "prvi"}])
def test_invalid_listing_is_rejected(client, params):
    assert client.get("/api/change-logs", params=params).status_code == 422


def test_unknown_semester_is_not_found(client):
    assert client.get("/api/change-logs", params={"semester_id": 1}).status_code == 404


def test_log_cannot_be_changed_through_the_api(client):
    client.post("/api/rooms", json={"name": "U1"})
    log_id = client.get("/api/change-logs").json()[0]["id"]

    assert client.post("/api/change-logs", json={}).status_code == 405
    for method in ("put", "patch", "delete"):
        assert client.request(method, f"/api/change-logs/{log_id}").status_code in (404, 405)
