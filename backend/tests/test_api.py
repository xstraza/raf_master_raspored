"""API za pregled uvezenih podataka. Podaci su iz tests/data/raspodela_primer.json."""

import pytest
from sqlalchemy import select

from app.models import Course, Semester, StudyProgram, Teacher, Term

pytestmark = pytest.mark.usefixtures("imported")


def semester_id(session, term: Term) -> int:
    return session.scalars(select(Semester.id).where(Semester.term == term)).one()


def test_teachers_are_listed_by_last_name(client):
    response = client.get("/api/teachers")

    assert response.status_code == 200
    assert [t["last_name"] for t in response.json()] == ["Anic", "Jovanovic", "Milic", "Petrovic"]


def test_teacher_has_the_fields_the_page_shows(client):
    teacher = client.get("/api/teachers").json()[0]

    assert teacher == {
        "id": teacher["id"],
        "first_name": "Ana-Marija",
        "last_name": "Anic",
        "email": "aanic@example.edu",
        "title": "assistant",
    }


def test_teachers_can_be_filtered_by_title(client):
    response = client.get("/api/teachers", params={"title": "teacher"})

    assert [t["last_name"] for t in response.json()] == ["Jovanovic", "Petrovic"]


@pytest.mark.parametrize(
    ("q", "expected"),
    [
        ("petr", ["Petrovic"]),
        ("ANA", ["Anic"]),
        ("mila milic", ["Milic"]),
        ("milic mila", ["Milic"]),
        ("mila petrovic", []),
        ("ic", ["Anic", "Jovanovic", "Milic", "Petrovic"]),
        ("%", []),
        ("  ", ["Anic", "Jovanovic", "Milic", "Petrovic"]),
    ],
)
def test_teachers_can_be_searched_by_name(client, q, expected):
    response = client.get("/api/teachers", params={"q": q})

    assert [t["last_name"] for t in response.json()] == expected


def test_unknown_title_is_rejected(client):
    assert client.get("/api/teachers", params={"title": "dekan"}).status_code == 422


def test_study_programs_are_listed_by_code(client):
    response = client.get("/api/study-programs")

    assert [p["code"] for p in response.json()] == ["RI", "RN", "S", "SI"]


def test_courses_are_listed_by_study_semester_then_name(client):
    response = client.get("/api/courses")

    assert response.status_code == 200
    assert [(c["study_semester"], c["name"]) for c in response.json()] == [
        (1, "Algebra"),
        (1, "Uvod u programiranje"),
        (1, "Uvod u programiranje"),
        (4, "Baze podataka"),
        (5, "Kompajleri"),
    ]


def test_course_has_the_fields_the_page_shows(client):
    course = next(c for c in client.get("/api/courses").json() if c["name"] == "Baze podataka")

    assert sorted(p["code"] for p in course["study_programs"]) == ["RI", "RN", "SI"]
    assert {k: v for k, v in course.items() if k not in ("id", "study_programs")} == {
        "name": "Baze podataka",
        "study_semester": 4,
        "lecture_hours": 3,
        "exercise_hours": 2,
        "practicum_hours": None,
        "mandatory": True,
        "lecture_sessions": 1,
        "exercise_sessions": 3,
    }


def test_courses_can_be_filtered_by_study_program(client, session):
    program_id = session.scalars(select(StudyProgram.id).where(StudyProgram.code == "SI")).one()

    response = client.get("/api/courses", params={"study_program_id": program_id})

    assert [c["name"] for c in response.json()] == ["Baze podataka", "Kompajleri"]


def test_courses_can_be_filtered_by_study_semester(client):
    response = client.get("/api/courses", params={"study_semester": 1})

    assert [c["name"] for c in response.json()] == ["Algebra", "Uvod u programiranje", "Uvod u programiranje"]


def test_courses_can_be_searched_by_name(client):
    response = client.get("/api/courses", params={"q": "PROGRAM"})

    assert [c["name"] for c in response.json()] == ["Uvod u programiranje", "Uvod u programiranje"]


def test_course_filters_combine(client, session):
    program_id = session.scalars(select(StudyProgram.id).where(StudyProgram.code == "S")).one()

    response = client.get("/api/courses", params={"q": "uvod", "study_program_id": program_id, "study_semester": 1})

    assert [[p["code"] for p in c["study_programs"]] for c in response.json()] == [["S"]]


def test_study_semester_outside_one_to_eight_is_rejected(client):
    assert client.get("/api/courses", params={"study_semester": 9}).status_code == 422


def test_semesters_are_listed_with_winter_first(client):
    response = client.get("/api/semesters")

    assert [(s["academic_year"], s["term"]) for s in response.json()] == [
        ("2026/27", "winter"),
        ("2026/27", "summer"),
    ]


def test_allocations_belong_to_the_chosen_semester(client, session):
    winter = client.get(f"/api/semesters/{semester_id(session, Term.WINTER)}/allocations").json()
    summer = client.get(f"/api/semesters/{semester_id(session, Term.SUMMER)}/allocations").json()

    assert len(winter) == 9
    assert {a["course"]["name"] for a in summer} == {"Baze podataka"}
    assert len(summer) == 2


def test_allocations_are_ordered_by_course_with_lectures_first(client, session):
    summer = client.get(f"/api/semesters/{semester_id(session, Term.SUMMER)}/allocations").json()

    assert [a["class_type"] for a in summer] == ["lecture", "exercise"]


def test_allocation_shows_course_teacher_type_and_class_sessions(client, session):
    summer = client.get(f"/api/semesters/{semester_id(session, Term.SUMMER)}/allocations").json()
    exercises = summer[1]

    assert exercises["course"]["name"] == "Baze podataka"
    assert exercises["course"]["study_semester"] == 4
    assert sorted(p["code"] for p in exercises["course"]["study_programs"]) == ["RI", "RN", "SI"]
    assert (exercises["teacher"]["first_name"], exercises["teacher"]["last_name"]) == ("Ana-Marija", "Anic")
    assert exercises["session_count"] == 2
    assert [(s["ordinal"], s["duration_slots"]) for s in exercises["class_sessions"]] == [(1, 2), (2, 2)]
    assert all(s["teacher"]["last_name"] == "Anic" for s in exercises["class_sessions"])
    assert all(s["student_groups"] == [] for s in exercises["class_sessions"])


def test_class_sessions_of_repeaters_show_their_group(client, session):
    winter = client.get(f"/api/semesters/{semester_id(session, Term.WINTER)}/allocations").json()
    algebra = [a for a in winter if a["course"]["name"] == "Algebra"]

    groups = [[g["name"] for g in s["student_groups"]] for a in algebra for s in a["class_sessions"]]

    assert groups == [["Algebra - ponovci"], ["Algebra - ponovci"]]


def test_allocations_can_be_filtered_by_teacher(client, session):
    teacher_id = session.scalars(select(Teacher.id).where(Teacher.last_name == "Petrovic")).one()

    response = client.get(
        f"/api/semesters/{semester_id(session, Term.WINTER)}/allocations", params={"teacher_id": teacher_id}
    )

    assert [(a["course"]["name"], a["class_type"]) for a in response.json()] == [
        ("Algebra", "lecture"),
        ("Uvod u programiranje", "lecture"),
        ("Uvod u programiranje", "lecture"),
    ]


def test_allocations_can_be_filtered_by_course(client, session):
    course_id = session.scalars(select(Course.id).where(Course.external_id == 10)).one()

    response = client.get(
        f"/api/semesters/{semester_id(session, Term.WINTER)}/allocations", params={"course_id": course_id}
    )

    assert [(a["class_type"], a["teacher"]["last_name"], a["session_count"]) for a in response.json()] == [
        ("lecture", "Petrovic", 1),
        ("exercise", "Anic", 1),
        ("exercise", "Milic", 2),
    ]


def test_allocations_of_unknown_semester_are_not_found(client):
    response = client.get("/api/semesters/999999/allocations")

    assert response.status_code == 404
    assert response.json() == {"detail": "Semestar ne postoji."}
