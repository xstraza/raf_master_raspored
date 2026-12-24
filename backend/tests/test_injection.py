"""Otpornost na ubacivanje (OWASP A05, rizik R11 iz docs/bezbednost.md).

Zaštita već postoji: upiti idu kroz ORM sa parametrima, `escape_like` čuva znakove
pretrage, a pydantic šeme odbijaju neispravan unos. Ovi testovi je dokazuju.
Podaci su iz tests/data/raspodela_primer.json.
"""

import pytest
from sqlalchemy import func, select

from app.models import Course, Teacher

pytestmark = pytest.mark.usefixtures("imported")

TEACHERS = ["Anic", "Jovanovic", "Milic", "Petrovic"]

SQL_INPUTS = [
    "'",
    '"',
    "' OR '1'='1",
    "' OR 1=1 --",
    "'; DROP TABLE teacher; --",
    "') UNION SELECT NULL, version() --",
    "1; SELECT pg_sleep(5)",
    "/* */",
    "\\",
    "\\' OR 1=1 --",
]

SCRIPTS = [
    "<script>alert(1)</script>",
    "<img src=x onerror=alert(1)>",
    '"><svg onload=alert(1)>',
    "<b>Petar</b> & 'Mika'",
]

# Trag interne greške koji odgovor ne sme da sadrži.
LEAKS = ["Traceback", "sqlalchemy", "psycopg", "syntax error", 'File "']


def teacher(last_name: str) -> dict:
    return {"first_name": "Test", "last_name": last_name, "title": "teacher"}


def course(name: str) -> dict:
    return {
        "name": name,
        "study_semester": 1,
        "lecture_hours": 2,
        "exercise_hours": 2,
        "practicum_hours": None,
        "mandatory": True,
        "lecture_sessions": 1,
        "exercise_sessions": 1,
    }


def rows(session, table) -> int:
    return session.scalar(select(func.count()).select_from(table))


def last_names(client, q: str) -> list[str]:
    response = client.get("/api/teachers", params={"q": q})
    assert response.status_code == 200
    return [found["last_name"] for found in response.json()]


def course_names(client, q: str) -> list[str]:
    response = client.get("/api/courses", params={"q": q})
    assert response.status_code == 200
    return [found["name"] for found in response.json()]


# SQL u pretrazi


@pytest.mark.parametrize("q", SQL_INPUTS)
def test_sql_in_teacher_search_finds_nothing_and_changes_nothing(client, session, q):
    assert last_names(client, q) == []

    assert rows(session, Teacher) == len(TEACHERS)
    assert last_names(client, "") == TEACHERS


@pytest.mark.parametrize("q", SQL_INPUTS)
def test_sql_in_course_search_finds_nothing_and_changes_nothing(client, session, q):
    before = course_names(client, "")

    assert course_names(client, q) == []

    assert rows(session, Course) == len(before)
    assert course_names(client, "") == before


def test_search_with_a_quote_finds_the_name_with_a_quote(client):
    client.post("/api/teachers", json=teacher("O'Brien"))

    assert last_names(client, "o'br") == ["O'Brien"]
    assert last_names(client, "' OR '1'='1") == []


# Znakovi % i _


@pytest.mark.parametrize(
    ("q", "expected"),
    [
        ("%", ["100%"]),
        ("_", ["A_B"]),
        ("a_b", ["A_B"]),
        ("\\", ["C\\D"]),
        ("%%", []),
        ("__", []),
        ("\\%", []),
        ("a%b", []),
    ],
)
def test_wildcards_in_teacher_search_mean_themselves(client, q, expected):
    for last_name in ["100%", "A_B", "AxB", "C\\D"]:
        assert client.post("/api/teachers", json=teacher(last_name)).status_code == 201

    assert last_names(client, q) == expected


@pytest.mark.parametrize(
    ("q", "expected"),
    [
        ("%", ["100% praksa"]),
        ("_", ["Web_programiranje"]),
        ("web_p", ["Web_programiranje"]),
        ("\\", ["C\\C++"]),
        ("a%a", []),
    ],
)
def test_wildcards_in_course_search_mean_themselves(client, q, expected):
    for name in ["100% praksa", "Web_programiranje", "Web programiranje", "C\\C++"]:
        assert client.post("/api/courses", json=course(name)).status_code == 201

    assert course_names(client, q) == expected


# HTML i skripta u tekstu


@pytest.mark.parametrize("text", SCRIPTS + SQL_INPUTS[:7])
def test_markup_and_sql_in_a_teacher_name_are_stored_as_text(client, session, text):
    response = client.post("/api/teachers", json={"first_name": text, "last_name": text, "title": "teacher"})

    assert response.status_code == 201
    assert response.headers["content-type"] == "application/json"
    created = response.json()
    assert (created["first_name"], created["last_name"]) == (text, text)
    assert session.get(Teacher, created["id"]).last_name == text
    assert text in [found["last_name"] for found in client.get("/api/teachers").json()]
    assert rows(session, Teacher) == len(TEACHERS) + 1


@pytest.mark.parametrize("text", SCRIPTS)
def test_markup_in_other_names_is_stored_as_text(client, text):
    created_course = client.post("/api/courses", json=course(text))
    created_room = client.post("/api/rooms", json={"name": text})
    created_program = client.post("/api/study-programs", json={"code": "X", "name": text})

    for response in (created_course, created_room, created_program):
        assert response.status_code == 201
        assert response.headers["content-type"] == "application/json"
        assert response.json()["name"] == text


# Neispravan unos


@pytest.mark.parametrize(
    ("method", "path", "options"),
    [
        ("get", "/api/teachers", {"params": {"title": "' OR 1=1 --"}}),
        ("get", "/api/courses", {"params": {"study_semester": "1 OR 1=1"}}),
        ("get", "/api/courses", {"params": {"study_program_id": "1; DROP TABLE course"}}),
        ("patch", "/api/teachers/1 OR 1=1", {"json": {"first_name": "Petar"}}),
        ("delete", "/api/teachers/1;DROP TABLE teacher", {}),
        ("delete", "/api/rooms/'", {}),
        ("get", "/api/semesters/1 OR 1=1/schedule", {}),
        ("post", "/api/teachers", {"json": {**teacher("Peric"), "email": "a@b.rs' OR '1'='1"}}),
        ("post", "/api/teachers", {"json": {**teacher("Peric"), "title": "teacher'--"}}),
        ("post", "/api/teachers", {"json": teacher("x" * 101)}),
        ("post", "/api/teachers", {"content": "{'first_name': ", "headers": {"content-type": "application/json"}}),
        ("post", "/api/courses", {"json": {**course("Mreze"), "study_semester": "1 OR 1=1"}}),
    ],
)
def test_invalid_input_is_refused_without_an_internal_error(client, session, method, path, options):
    courses = rows(session, Course)

    response = client.request(method, path, **options)

    assert response.status_code == 422
    assert response.headers["content-type"] == "application/json"
    assert not [leak for leak in LEAKS if leak in response.text]
    assert rows(session, Teacher) == len(TEACHERS)
    assert rows(session, Course) == courses


@pytest.mark.parametrize(
    ("method", "path", "options"),
    [
        ("get", "/api/teachers", {"params": {"q": "\x00"}}),
        ("get", "/api/courses", {"params": {"q": "a\x00b"}}),
        ("post", "/api/teachers", {"json": teacher("Peric\x00")}),
        ("patch", "/api/teachers/99999999999999999999", {"json": {"first_name": "Petar"}}),
        ("delete", "/api/rooms/99999999999999999999", {}),
        ("get", "/api/courses", {"params": {"study_program_id": "99999999999999999999"}}),
    ],
)
def test_value_the_database_cannot_take_is_refused_without_its_message(client, method, path, options):
    """NUL u tekstu i broj van opsega stižu do baze. Njena poruka ne sme u odgovor."""
    response = client.request(method, path, **options)

    assert response.status_code == 422
    assert response.json() == {"detail": "Neispravan unos."}
