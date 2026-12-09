"""API za unos, izmenu i brisanje matičnih podataka. Podaci su iz tests/data/raspodela_primer.json."""

import pytest
from sqlalchemy import select

from app.models import Teacher

pytestmark = pytest.mark.usefixtures("imported")

NEW_TEACHER = {"first_name": "Nikola", "last_name": "Nikolic", "email": "nnikolic@example.edu", "title": "teacher"}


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
