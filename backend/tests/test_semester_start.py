"""Pokretanje semestra: datumi i zaključavanje konačne verzije. Raspored je iz primera u test_schedule_import."""

import pytest
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.importing.convert import convert
from app.importing.loader import load
from app.importing.schedule_reader import parse_schedule
from app.models import (
    ChangeLog,
    FinalVersionLocked,
    Placement,
    ScheduleOrigin,
    ScheduleStatus,
    ScheduleVersion,
    Semester,
    Term,
)
from tests.test_schedule_import import RECORDS, ROWS, YEAR

DATES = {"start_date": "2026-10-05", "end_date": "2027-01-15"}


@pytest.fixture
def winter(session: Session) -> Semester:
    """Zimski semestar sa konačnom verzijom iz uvezenog rasporeda."""
    load(session, parse_schedule(convert(ROWS, RECORDS)[0]), YEAR)
    return session.scalars(select(Semester).where(Semester.term == Term.WINTER)).one()


@pytest.fixture
def started(client, winter: Semester) -> Semester:
    assert client.post(f"/api/semesters/{winter.id}/start", json=DATES).status_code == 200
    return winter


def final_version(session: Session, semester: Semester) -> ScheduleVersion:
    return session.scalars(select(ScheduleVersion).where(ScheduleVersion.semester_id == semester.id)).one()


def test_semester_is_listed_without_dates_until_it_is_started(client, winter):
    listed = {s["id"]: s for s in client.get("/api/semesters").json()}

    assert (listed[winter.id]["start_date"], listed[winter.id]["end_date"]) == (None, None)


def test_starting_sets_the_dates_and_is_logged(client, session, winter):
    response = client.post(f"/api/semesters/{winter.id}/start", json=DATES)

    assert response.status_code == 200
    assert response.json() == {"id": winter.id, "academic_year": YEAR, "term": "winter", **DATES}
    assert client.get("/api/semesters").json()[0]["start_date"] == "2026-10-05"
    log = session.scalars(select(ChangeLog)).one()
    assert (log.entity, log.entity_id, log.action, log.details) == ("semester", winter.id, "start", DATES)


def test_semester_without_a_final_version_cannot_be_started(client, session, winter):
    summer = session.scalars(select(Semester).where(Semester.term == Term.SUMMER)).one()

    response = client.post(f"/api/semesters/{summer.id}/start", json=DATES)

    assert response.status_code == 422
    assert response.json()["detail"] == "Semestar nema konačnu verziju rasporeda."
    assert summer.start_date is None


def test_first_day_must_not_be_after_the_last(client, winter):
    response = client.post(
        f"/api/semesters/{winter.id}/start", json={"start_date": "2027-01-15", "end_date": "2026-10-05"}
    )

    assert response.status_code == 422
    assert response.json()["detail"] == "Prvi dan nastave mora da bude pre poslednjeg."
    assert winter.start_date is None


def test_semester_may_last_a_single_day(client, winter):
    day = {"start_date": "2026-10-05", "end_date": "2026-10-05"}

    assert client.post(f"/api/semesters/{winter.id}/start", json=day).status_code == 200


@pytest.mark.parametrize("body", [{}, {"start_date": "2026-10-05"}, {"start_date": "5. 10.", "end_date": "2027-01-15"}])
def test_both_dates_are_required_and_must_be_dates(client, winter, body):
    assert client.post(f"/api/semesters/{winter.id}/start", json=body).status_code == 422


def test_started_semester_cannot_be_started_again(client, started):
    response = client.post(f"/api/semesters/{started.id}/start", json=DATES)

    assert response.status_code == 409
    assert response.json()["detail"] == "Semestar je već pokrenut."


def test_unknown_semester_is_not_found(client, winter):
    assert client.post("/api/semesters/0/start", json=DATES).status_code == 404
    assert client.delete("/api/semesters/0/start").status_code == 404


def test_class_of_a_started_semester_cannot_be_moved_in_the_typical_week(client, session, started):
    placement = session.scalars(select(Placement).where(Placement.day == 4)).one()

    response = client.patch(f"/api/placements/{placement.id}", json={"day": 0, "start_slot": 5})

    assert response.status_code == 409
    assert response.json()["detail"] == "Semestar je pokrenut, pa se tipska nedelja više ne menja."
    session.refresh(placement)
    assert (placement.day, placement.start_slot) == (4, 10)


def test_draft_of_a_started_semester_can_still_be_edited(client, session, started):
    final = session.scalars(select(Placement).where(Placement.day == 4)).one()
    draft = ScheduleVersion(semester=started, name="Nacrt", origin=ScheduleOrigin.COPY)
    copy = Placement(
        schedule_version=draft, class_session=final.class_session, room=final.room, day=4, start_slot=10
    )
    session.add(copy)
    session.flush()

    assert client.patch(f"/api/placements/{copy.id}", json={"day": 0, "start_slot": 5}).status_code == 200


def test_final_version_of_a_started_semester_cannot_become_a_draft(session, started):
    final_version(session, started).status = ScheduleStatus.DRAFT

    with pytest.raises(FinalVersionLocked):
        session.flush()


def test_final_version_of_a_started_semester_cannot_be_deleted(session, started):
    session.delete(final_version(session, started))

    with pytest.raises(FinalVersionLocked):
        session.flush()


def test_started_semester_cannot_get_another_final_version(session, started):
    draft = ScheduleVersion(semester=started, name="Nacrt", origin=ScheduleOrigin.MANUAL)
    session.add(draft)
    session.flush()

    draft.status = ScheduleStatus.FINAL
    with pytest.raises(FinalVersionLocked):
        session.flush()


def test_started_semester_cannot_get_a_second_final_version_when_it_is_new(session, started):
    session.add(
        ScheduleVersion(semester=started, name="Druga", origin=ScheduleOrigin.MANUAL, status=ScheduleStatus.FINAL)
    )

    with pytest.raises(IntegrityError):
        session.flush()


def test_draft_of_a_started_semester_can_be_deleted(session, started):
    draft = ScheduleVersion(semester=started, name="Nacrt", origin=ScheduleOrigin.MANUAL)
    session.add(draft)
    session.flush()

    session.delete(draft)
    session.flush()

    assert final_version(session, started).status is ScheduleStatus.FINAL


def test_version_of_a_semester_that_is_not_started_can_change_status(session, winter):
    version = final_version(session, winter)

    version.status = ScheduleStatus.DRAFT
    session.flush()

    assert version.status is ScheduleStatus.DRAFT


def test_stopping_clears_the_dates_and_unlocks_the_typical_week(client, session, started):
    placement = session.scalars(select(Placement).where(Placement.day == 4)).one()

    response = client.delete(f"/api/semesters/{started.id}/start")

    assert response.status_code == 200
    assert (response.json()["start_date"], response.json()["end_date"]) == (None, None)
    assert client.patch(f"/api/placements/{placement.id}", json={"day": 0, "start_slot": 5}).status_code == 200
    actions = [(log.action, log.details) for log in session.scalars(select(ChangeLog).order_by(ChangeLog.id))]
    assert actions[:2] == [("start", DATES), ("stop", DATES)]


def test_semester_that_is_not_started_cannot_be_stopped(client, winter):
    response = client.delete(f"/api/semesters/{winter.id}/start")

    assert response.status_code == 409
    assert response.json()["detail"] == "Semestar nije pokrenut."


@pytest.mark.parametrize(
    "dates",
    [
        {"start_date": "2026-10-05"},
        {"end_date": "2027-01-15"},
        {"start_date": "2027-01-15", "end_date": "2026-10-05"},
    ],
)
def test_database_refuses_one_date_without_the_other_and_a_reversed_range(session, winter, dates):
    with pytest.raises(IntegrityError):
        session.execute(Semester.__table__.update().values(**dates))
