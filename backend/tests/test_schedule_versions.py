"""Spisak verzija rasporeda i prikaz izabrane verzije. Raspored je iz primera u test_schedule_import."""

import datetime

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.importing.convert import convert
from app.importing.loader import load
from app.importing.schedule_reader import parse_schedule
from app.models import Placement, ScheduleOrigin, ScheduleStatus, ScheduleVersion, Semester
from tests.test_schedule_import import RECORDS, ROWS, YEAR


@pytest.fixture
def final(session: Session) -> ScheduleVersion:
    """Konačna verzija uvezenog rasporeda."""
    load(session, parse_schedule(convert(ROWS, RECORDS)[0]), YEAR)
    return session.scalars(select(ScheduleVersion)).one()


def draft(session: Session, final: ScheduleVersion, name: str, created_at: datetime.datetime, keep: int) -> ScheduleVersion:
    """Nacrt sa prvih `keep` smeštaja konačne verzije, svaki pomeren na subotu."""
    version = ScheduleVersion(
        semester_id=final.semester_id, name=name, origin=ScheduleOrigin.GENERATED, created_at=created_at
    )
    for placement in sorted(final.placements, key=lambda p: p.id)[:keep]:
        version.placements.append(
            Placement(class_session_id=placement.class_session_id, room_id=placement.room_id, day=5, start_slot=0)
        )
    session.add(version)
    session.flush()
    return version


def at(hour: int) -> datetime.datetime:
    return datetime.datetime(2026, 12, 30, hour, tzinfo=datetime.UTC)


def test_versions_are_listed_with_the_final_one_first_then_newest(client, session, final):
    older = draft(session, final, "Starija", at(8), keep=2)
    newer = draft(session, final, "Novija", at(9), keep=0)

    response = client.get(f"/api/semesters/{final.semester_id}/schedule-versions")

    assert response.status_code == 200
    rows = response.json()
    assert [row["id"] for row in rows] == [final.id, newer.id, older.id]
    assert [row["status"] for row in rows] == ["final", "draft", "draft"]
    assert [row["placements"] for row in rows] == [len(final.placements), 0, 2]
    assert rows[1] | {"created_at": None} == {
        "id": newer.id,
        "name": "Novija",
        "status": "draft",
        "origin": "generated",
        "created_at": None,
        "placements": 0,
    }


def test_versions_of_another_semester_are_not_listed(client, session, final):
    other = session.scalars(select(Semester).where(Semester.id != final.semester_id)).first()
    if other is None:
        source = final.semester
        other = Semester(
            academic_year="2030/31",
            term=source.term,
            days=source.days,
            first_slot_start=source.first_slot_start,
            slots_per_day=source.slots_per_day,
            slot_minutes=source.slot_minutes,
        )
        session.add(other)
        session.flush()

    assert client.get(f"/api/semesters/{other.id}/schedule-versions").json() == []


def test_versions_of_unknown_semester_are_not_found(client):
    assert client.get("/api/semesters/999999/schedule-versions").status_code == 404


def test_schedule_without_a_choice_is_the_final_version(client, session, final):
    draft(session, final, "Nacrt", at(9), keep=2)

    body = client.get(f"/api/semesters/{final.semester_id}/schedule").json()

    assert body["version"] == {"id": final.id, "name": final.name, "status": "final"}
    assert len(body["placements"]) == len(final.placements)


def test_schedule_shows_the_chosen_version(client, session, final):
    version = draft(session, final, "Nacrt", at(9), keep=2)

    response = client.get(f"/api/semesters/{final.semester_id}/schedule", params={"version_id": version.id})

    assert response.status_code == 200
    body = response.json()
    assert body["version"] == {"id": version.id, "name": "Nacrt", "status": "draft"}
    assert [(p["day"], p["start_slot"]) for p in body["placements"]] == [(5, 0), (5, 0)]
    assert {p["id"] for p in body["placements"]} == {p.id for p in version.placements}


def test_empty_version_has_no_placements(client, session, final):
    version = draft(session, final, "Prazna", at(9), keep=0)

    body = client.get(f"/api/semesters/{final.semester_id}/schedule", params={"version_id": version.id}).json()

    assert body["version"]["id"] == version.id
    assert body["placements"] == []


def test_unknown_version_is_not_found(client, final):
    response = client.get(f"/api/semesters/{final.semester_id}/schedule", params={"version_id": 999999})

    assert response.status_code == 404
    assert response.json()["detail"] == "Verzija rasporeda ne postoji."


def test_version_of_another_semester_is_not_found(client, final):
    response = client.get("/api/semesters/999999/schedule", params={"version_id": final.id})

    assert response.status_code == 404


def test_draft_is_not_shown_by_dates(client, session, final):
    version = draft(session, final, "Nacrt", at(9), keep=1)
    start = client.post(
        f"/api/semesters/{final.semester_id}/start", json={"start_date": "2026-10-05", "end_date": "2027-01-15"}
    )
    assert start.status_code == 200, start.text

    by_dates = client.get(
        f"/api/semesters/{final.semester_id}/schedule", params={"version_id": version.id, "week": "2026-10-05"}
    )
    typical = client.get(f"/api/semesters/{final.semester_id}/schedule", params={"version_id": version.id})
    chosen_final = client.get(
        f"/api/semesters/{final.semester_id}/schedule", params={"version_id": final.id, "week": "2026-10-05"}
    )

    assert by_dates.status_code == 409
    assert by_dates.json()["detail"] == "Po datumima se prikazuje samo konačna verzija."
    assert typical.status_code == 200
    assert chosen_final.status_code == 200
