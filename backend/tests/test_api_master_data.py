"""API za unos, izmenu i brisanje matičnih podataka. Podaci su iz tests/data/raspodela_primer.json."""

import pytest
from sqlalchemy import select

from app.models import (
    ClassSession,
    Course,
    Placement,
    Room,
    ScheduleOrigin,
    ScheduleVersion,
    Semester,
    StudentGroup,
    StudyProgram,
    Teacher,
    Term,
)

pytestmark = pytest.mark.usefixtures("imported")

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


def semester_id(session, term: Term) -> int:
    return session.scalars(select(Semester.id).where(Semester.term == term)).one()


def program_id(session, code: str) -> int:
    return session.scalars(select(StudyProgram.id).where(StudyProgram.code == code)).one()


def teacher_id(session, last_name: str) -> int:
    return session.scalars(select(Teacher.id).where(Teacher.last_name == last_name)).one()


# Nastavnici


def test_teacher_is_created(client):
    response = client.post("/api/teachers", json=NEW_TEACHER)

    assert response.status_code == 201
    assert response.json() == {"id": response.json()["id"], **NEW_TEACHER}
    assert "Nikolic" in [t["last_name"] for t in client.get("/api/teachers").json()]


def test_teacher_text_is_trimmed(client):
    response = client.post("/api/teachers", json={**NEW_TEACHER, "first_name": "  Nikola ", "email": " n@example.edu "})

    assert (response.json()["first_name"], response.json()["email"]) == ("Nikola", "n@example.edu")


def test_teachers_without_email_do_not_conflict(client):
    first = client.post("/api/teachers", json={**NEW_TEACHER, "email": ""})
    second = client.post("/api/teachers", json={**NEW_TEACHER, "email": "  "})

    assert (first.status_code, second.status_code) == (201, 201)
    assert first.json()["email"] is None
    assert second.json()["email"] is None


@pytest.mark.parametrize(
    "change",
    [{"first_name": " "}, {"last_name": None}, {"title": "dekan"}, {"email": "bez-znaka"}, {"first_name": "x" * 101}],
)
def test_invalid_teacher_is_rejected(client, change):
    assert client.post("/api/teachers", json={**NEW_TEACHER, **change}).status_code == 422


def test_teacher_without_required_field_is_rejected(client):
    assert client.post("/api/teachers", json={"first_name": "Nikola"}).status_code == 422


def test_existing_email_is_a_conflict(client):
    response = client.post("/api/teachers", json={**NEW_TEACHER, "email": "AAnic@example.edu"})

    assert response.status_code == 409
    assert response.json() == {"detail": "Nastavnik sa ovim imejlom već postoji.", "can_confirm": False}


def test_teacher_update_changes_only_sent_fields(client, session):
    id = teacher_id(session, "Anic")

    response = client.patch(f"/api/teachers/{id}", json={"title": "teacher"})

    assert response.status_code == 200
    assert response.json() == {
        "id": id,
        "first_name": "Ana-Marija",
        "last_name": "Anic",
        "email": "aanic@example.edu",
        "title": "teacher",
    }


def test_teacher_update_keeps_external_id(client, session):
    id = teacher_id(session, "Anic")
    external_id = session.get(Teacher, id).external_id

    client.patch(f"/api/teachers/{id}", json={"last_name": "Anic Peric", "external_id": 999})

    assert session.get(Teacher, id).external_id == external_id


def test_teacher_email_can_be_cleared_and_kept(client, session):
    id = teacher_id(session, "Anic")

    assert client.patch(f"/api/teachers/{id}", json={"email": "aanic@example.edu"}).status_code == 200
    assert client.patch(f"/api/teachers/{id}", json={"email": ""}).json()["email"] is None


def test_teacher_update_to_existing_email_is_a_conflict(client, session):
    client.post("/api/teachers", json=NEW_TEACHER)

    response = client.patch(f"/api/teachers/{teacher_id(session, 'Anic')}", json={"email": NEW_TEACHER["email"]})

    assert response.status_code == 409


def test_invalid_teacher_update_is_rejected(client, session):
    response = client.patch(f"/api/teachers/{teacher_id(session, 'Anic')}", json={"first_name": None})

    assert response.status_code == 422


def test_unused_teacher_is_deleted(client):
    id = client.post("/api/teachers", json=NEW_TEACHER).json()["id"]

    assert client.delete(f"/api/teachers/{id}").status_code == 204
    assert "Nikolic" not in [t["last_name"] for t in client.get("/api/teachers").json()]


def test_teacher_in_use_is_not_deleted(client, session):
    response = client.delete(f"/api/teachers/{teacher_id(session, 'Petrovic')}")

    assert response.status_code == 409
    assert response.json() == {
        "detail": "Nastavnik ne može da se obriše jer se koristi. Broj raspodela: 3, broj časova: 3.",
        "can_confirm": False,
    }
    assert "Petrovic" in [t["last_name"] for t in client.get("/api/teachers").json()]


def test_unknown_teacher_is_not_found(client):
    assert client.patch("/api/teachers/999999", json={"title": "teacher"}).status_code == 404
    assert client.delete("/api/teachers/999999").json() == {"detail": "Nastavnik ne postoji."}


# Studijski programi


def test_study_program_is_created(client):
    response = client.post("/api/study-programs", json={"code": " IT ", "name": ""})

    assert response.status_code == 201
    assert response.json() == {"id": response.json()["id"], "code": "IT", "name": None}


def test_study_program_is_updated(client, session):
    response = client.patch(f"/api/study-programs/{program_id(session, 'RN')}", json={"name": "Računarske nauke"})

    assert response.status_code == 200
    assert (response.json()["code"], response.json()["name"]) == ("RN", "Računarske nauke")


def test_study_program_without_code_is_rejected(client):
    assert client.post("/api/study-programs", json={"code": "", "name": "Bez oznake"}).status_code == 422


def test_existing_program_code_is_a_conflict(client, session):
    created = client.post("/api/study-programs", json={"code": "RN"})
    renamed = client.patch(f"/api/study-programs/{program_id(session, 'SI')}", json={"code": "RN"})
    same = client.patch(f"/api/study-programs/{program_id(session, 'SI')}", json={"code": "SI"})

    assert (created.status_code, renamed.status_code, same.status_code) == (409, 409, 200)
    assert created.json()["detail"] == "Studijski program sa ovom oznakom već postoji."


def test_unused_study_program_is_deleted(client):
    id = client.post("/api/study-programs", json={"code": "IT"}).json()["id"]

    assert client.delete(f"/api/study-programs/{id}").status_code == 204
    assert "IT" not in [p["code"] for p in client.get("/api/study-programs").json()]


def test_study_program_with_groups_is_not_deleted(client, session):
    id = program_id(session, "RN")
    session.add(StudentGroup(semester_id=semester_id(session, Term.WINTER), name="101", study_program_id=id))
    session.flush()

    response = client.delete(f"/api/study-programs/{id}", params={"confirm": True})

    assert response.status_code == 409
    assert response.json() == {
        "detail": "Studijski program ne može da se obriše jer ima grupe studenata. Broj grupa: 1.",
        "can_confirm": False,
    }


def test_study_program_on_courses_needs_confirmation(client, session):
    id = program_id(session, "SI")

    response = client.delete(f"/api/study-programs/{id}")

    assert response.status_code == 409
    assert response.json() == {
        "detail": "Studijski program je naveden na predmetima i brisanjem se uklanja sa njih. Broj predmeta: 2.",
        "can_confirm": True,
    }
    assert "SI" in [p["code"] for p in client.get("/api/study-programs").json()]


def test_confirmed_study_program_is_removed_from_courses(client, session):
    id = program_id(session, "SI")

    response = client.delete(f"/api/study-programs/{id}", params={"confirm": True})

    assert response.status_code == 204
    courses = client.get("/api/courses").json()
    assert len(courses) == 5
    assert all("SI" not in [p["code"] for p in course["study_programs"]] for course in courses)


def test_unknown_study_program_is_not_found(client):
    assert client.patch("/api/study-programs/999999", json={"name": "x"}).status_code == 404
    assert client.delete("/api/study-programs/999999").json() == {"detail": "Studijski program ne postoji."}


# Učionice


def test_rooms_are_listed_by_name(client):
    for name in ["U2", "Amfiteatar", "U1"]:
        client.post("/api/rooms", json={"name": name})

    assert [r["name"] for r in client.get("/api/rooms").json()] == ["Amfiteatar", "U1", "U2"]


def test_room_is_created_with_trimmed_text(client):
    response = client.post(
        "/api/rooms",
        json={"name": " U1 ", "capacity": 30, "room_type": " računarska ", "equipment": [" projektor ", "", "tabla", "projektor"]},
    )

    assert response.status_code == 201
    assert response.json() == {
        "id": response.json()["id"],
        "name": "U1",
        "capacity": 30,
        "room_type": "računarska",
        "equipment": ["projektor", "tabla"],
    }


def test_room_needs_only_a_name(client):
    response = client.post("/api/rooms", json={"name": "U1", "room_type": " "})

    assert response.status_code == 201
    assert (response.json()["capacity"], response.json()["room_type"], response.json()["equipment"]) == (None, None, [])


def test_room_is_updated(client):
    id = client.post("/api/rooms", json={"name": "U1", "capacity": 30, "equipment": ["tabla"]}).json()["id"]

    response = client.patch(f"/api/rooms/{id}", json={"capacity": None, "equipment": [" projektor "]})

    assert response.status_code == 200
    assert response.json() == {"id": id, "name": "U1", "capacity": None, "room_type": None, "equipment": ["projektor"]}


@pytest.mark.parametrize("room", [{"name": ""}, {"name": "U1", "capacity": 0}, {"name": "U1", "equipment": "tabla"}, {}])
def test_invalid_room_is_rejected(client, room):
    assert client.post("/api/rooms", json=room).status_code == 422


def test_existing_room_name_is_a_conflict(client):
    client.post("/api/rooms", json={"name": "U1"})
    other = client.post("/api/rooms", json={"name": "U2"}).json()["id"]

    created = client.post("/api/rooms", json={"name": "U1 "})
    renamed = client.patch(f"/api/rooms/{other}", json={"name": "U1"})

    assert (created.status_code, renamed.status_code) == (409, 409)
    assert created.json()["detail"] == "Učionica sa ovim nazivom već postoji."


def test_unused_room_is_deleted(client):
    id = client.post("/api/rooms", json={"name": "U1"}).json()["id"]

    assert client.delete(f"/api/rooms/{id}").status_code == 204
    assert client.get("/api/rooms").json() == []


def test_room_with_placements_is_not_deleted(client, session):
    id = client.post("/api/rooms", json={"name": "U1"}).json()["id"]
    class_session = session.scalars(select(ClassSession)).first()
    version = ScheduleVersion(
        semester_id=class_session.allocation.semester_id, name="Probna", origin=ScheduleOrigin.MANUAL
    )
    version.placements.append(Placement(class_session=class_session, room=session.get(Room, id), day=0, start_slot=0))
    session.add(version)
    session.flush()

    response = client.delete(f"/api/rooms/{id}")

    assert response.status_code == 409
    assert response.json() == {
        "detail": "Učionica ne može da se obriše jer ima smeštaje. Broj smeštaja: 1.",
        "can_confirm": False,
    }


def test_unknown_room_is_not_found(client):
    assert client.patch("/api/rooms/999999", json={"name": "x"}).status_code == 404
    assert client.delete("/api/rooms/999999").json() == {"detail": "Učionica ne postoji."}


# Predmeti


def test_course_is_created_with_study_programs(client, session):
    programs = [program_id(session, "RN"), program_id(session, "SI")]

    response = client.post("/api/courses", json={**NEW_COURSE, "study_program_ids": programs})

    assert response.status_code == 201
    course = response.json()
    assert sorted(p["code"] for p in course.pop("study_programs")) == ["RN", "SI"]
    assert course == {"id": course["id"], **NEW_COURSE}


def test_course_update_changes_only_sent_fields(client, session):
    id = session.scalars(select(Course.id).where(Course.name == "Baze podataka")).one()

    response = client.patch(f"/api/courses/{id}", json={"mandatory": False, "practicum_hours": 1})

    assert response.status_code == 200
    course = response.json()
    assert (course["name"], course["mandatory"], course["practicum_hours"]) == ("Baze podataka", False, 1)
    assert sorted(p["code"] for p in course["study_programs"]) == ["RI", "RN", "SI"]


def test_course_study_programs_are_replaced(client, session):
    id = session.scalars(select(Course.id).where(Course.name == "Baze podataka")).one()

    changed = client.patch(f"/api/courses/{id}", json={"study_program_ids": [program_id(session, "S")]})
    emptied = client.patch(f"/api/courses/{id}", json={"study_program_ids": []})

    assert [p["code"] for p in changed.json()["study_programs"]] == ["S"]
    assert emptied.json()["study_programs"] == []


def test_course_update_keeps_external_id(client, session):
    course = session.scalars(select(Course).where(Course.external_id == 10)).one()

    client.patch(f"/api/courses/{course.id}", json={"name": "Novi naziv", "external_id": 999})

    assert session.get(Course, course.id).external_id == 10


@pytest.mark.parametrize(
    "change",
    [
        {"name": ""},
        {"study_semester": 0},
        {"study_semester": 9},
        {"lecture_hours": -1},
        {"exercise_hours": -1},
        {"practicum_hours": -1},
        {"lecture_sessions": -1},
        {"exercise_sessions": -1},
        {"mandatory": None},
        {"study_program_ids": [999999]},
    ],
)
def test_invalid_course_is_rejected(client, session, change):
    id = session.scalars(select(Course.id).where(Course.name == "Baze podataka")).one()

    assert client.post("/api/courses", json={**NEW_COURSE, **change}).status_code == 422
    assert client.patch(f"/api/courses/{id}", json=change).status_code == 422


def test_course_update_does_not_change_class_sessions(client, session):
    id = session.scalars(select(Course.id).where(Course.name == "Baze podataka")).one()
    allocations_url = f"/api/semesters/{semester_id(session, Term.SUMMER)}/allocations"
    before = client.get(allocations_url).json()

    response = client.patch(
        f"/api/courses/{id}", json={"lecture_hours": 1, "exercise_hours": 4, "lecture_sessions": 5, "exercise_sessions": 0}
    )

    assert response.status_code == 200
    after = client.get(allocations_url).json()
    assert [a["session_count"] for a in after] == [a["session_count"] for a in before]
    assert [a["class_sessions"] for a in after] == [a["class_sessions"] for a in before]


def test_course_without_allocations_is_deleted_with_its_program_links(client, session):
    programs = [program_id(session, "RN"), program_id(session, "SI")]
    id = client.post("/api/courses", json={**NEW_COURSE, "study_program_ids": programs}).json()["id"]

    assert client.delete(f"/api/courses/{id}").status_code == 204
    assert "Operativni sistemi" not in [c["name"] for c in client.get("/api/courses").json()]
    assert [p["code"] for p in client.get("/api/study-programs").json()] == ["RI", "RN", "S", "SI"]


def test_course_with_allocations_is_not_deleted(client, session):
    id = session.scalars(select(Course.id).where(Course.name == "Baze podataka")).one()

    response = client.delete(f"/api/courses/{id}")

    assert response.status_code == 409
    assert response.json() == {
        "detail": "Predmet ne može da se obriše jer ima raspodele. Broj raspodela: 2.",
        "can_confirm": False,
    }


def test_unknown_course_is_not_found(client):
    assert client.patch("/api/courses/999999", json={"name": "x"}).status_code == 404
    assert client.delete("/api/courses/999999").json() == {"detail": "Predmet ne postoji."}


# Grupe studenata


def test_student_groups_are_listed_by_name_for_one_semester(client, session):
    winter = f"/api/semesters/{semester_id(session, Term.WINTER)}/student-groups"
    summer = f"/api/semesters/{semester_id(session, Term.SUMMER)}/student-groups"
    client.post(winter, json={"name": "102"})
    client.post(winter, json={"name": "101"})
    client.post(summer, json={"name": "201"})

    assert [g["name"] for g in client.get(winter).json()] == ["101", "102", "Algebra - ponovci"]
    assert [g["name"] for g in client.get(summer).json()] == ["201"]


def test_student_group_is_created_in_the_semester(client, session):
    winter = semester_id(session, Term.WINTER)
    rn = program_id(session, "RN")

    response = client.post(
        f"/api/semesters/{winter}/student-groups",
        json={"name": " 101 ", "study_program_id": rn, "study_year": 1, "size": 25},
    )

    assert response.status_code == 201
    assert response.json() == {
        "id": response.json()["id"],
        "semester_id": winter,
        "name": "101",
        "study_program": {"id": rn, "code": "RN", "name": None},
        "study_year": 1,
        "size": 25,
    }


def test_student_group_needs_only_a_name(client, session):
    response = client.post(f"/api/semesters/{semester_id(session, Term.WINTER)}/student-groups", json={"name": "Ponovci"})

    group = response.json()
    assert response.status_code == 201
    assert (group["study_program"], group["study_year"], group["size"]) == (None, None, None)


def test_student_group_is_updated_but_stays_in_its_semester(client, session):
    winter = semester_id(session, Term.WINTER)
    rn = program_id(session, "RN")
    id = client.post(
        f"/api/semesters/{winter}/student-groups", json={"name": "101", "study_program_id": rn, "size": 25}
    ).json()["id"]

    response = client.patch(
        f"/api/student-groups/{id}",
        json={"name": "101a", "study_program_id": None, "semester_id": semester_id(session, Term.SUMMER)},
    )

    assert response.status_code == 200
    group = response.json()
    assert (group["name"], group["study_program"], group["size"], group["semester_id"]) == ("101a", None, 25, winter)


@pytest.mark.parametrize(
    "group",
    [{"name": " "}, {}, {"name": "101", "size": 0}, {"name": "101", "study_year": 0}, {"name": "101", "study_program_id": 999999}],
)
def test_invalid_student_group_is_rejected(client, session, group):
    response = client.post(f"/api/semesters/{semester_id(session, Term.WINTER)}/student-groups", json=group)

    assert response.status_code == 422


def test_group_name_is_unique_within_a_semester_only(client, session):
    winter = f"/api/semesters/{semester_id(session, Term.WINTER)}/student-groups"
    summer = f"/api/semesters/{semester_id(session, Term.SUMMER)}/student-groups"
    client.post(winter, json={"name": "101"})
    other = client.post(winter, json={"name": "102"}).json()["id"]

    same_semester = client.post(winter, json={"name": "101"})
    renamed = client.patch(f"/api/student-groups/{other}", json={"name": "101"})
    other_semester = client.post(summer, json={"name": "101"})

    assert (same_semester.status_code, renamed.status_code, other_semester.status_code) == (409, 409, 201)
    assert same_semester.json()["detail"] == "Grupa sa ovim nazivom već postoji u semestru."


def test_unused_student_group_is_deleted(client, session):
    url = f"/api/semesters/{semester_id(session, Term.SUMMER)}/student-groups"
    id = client.post(url, json={"name": "201"}).json()["id"]

    assert client.delete(f"/api/student-groups/{id}").status_code == 204
    assert client.get(url).json() == []


def test_student_group_on_class_sessions_needs_confirmation(client, session):
    id = session.scalars(select(StudentGroup.id).where(StudentGroup.name == "Algebra - ponovci")).one()

    response = client.delete(f"/api/student-groups/{id}")

    assert response.status_code == 409
    assert response.json() == {
        "detail": "Grupa je navedena na časovima i brisanjem se uklanja sa njih. Broj časova: 2.",
        "can_confirm": True,
    }
    assert session.get(StudentGroup, id) is not None


def test_confirmed_student_group_is_removed_from_class_sessions(client, session):
    id = session.scalars(select(StudentGroup.id).where(StudentGroup.name == "Algebra - ponovci")).one()
    allocations_url = f"/api/semesters/{semester_id(session, Term.WINTER)}/allocations"
    sessions_before = sum(len(a["class_sessions"]) for a in client.get(allocations_url).json())

    response = client.delete(f"/api/student-groups/{id}", params={"confirm": True})

    assert response.status_code == 204
    allocations = client.get(allocations_url).json()
    assert sum(len(a["class_sessions"]) for a in allocations) == sessions_before
    assert all(s["student_groups"] == [] for a in allocations for s in a["class_sessions"])


def test_unknown_semester_or_student_group_is_not_found(client):
    assert client.get("/api/semesters/999999/student-groups").json() == {"detail": "Semestar ne postoji."}
    assert client.post("/api/semesters/999999/student-groups", json={"name": "101"}).status_code == 404
    assert client.patch("/api/student-groups/999999", json={"name": "101"}).status_code == 404
    assert client.delete("/api/student-groups/999999").json() == {"detail": "Grupa studenata ne postoji."}
