"""Neradni periodi pokrenutog semestra. Raspored je iz primera u test_schedule_import."""

import pytest
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.models import ChangeLog, NonTeachingPeriod, Semester
from tests.test_schedule_weeks import END, START, slots, started, week, winter  # noqa: F401

# Časovi iz primera: ponedeljak 0, utorak 0 i 2, sreda 8, četvrtak 4, petak 10.
# Dan primirja 2026. je sreda 11. 11.
ARMISTICE = {"from_date": "2026-11-11", "to_date": "2026-11-11", "label": "Dan primirja"}
MIDTERMS = {"from_date": "2026-11-23", "to_date": "2026-11-29", "label": "Prva kolokvijumska nedelja"}


def add(client, semester: Semester, period: dict):
    return client.post(f"/api/semesters/{semester.id}/non-teaching-periods", json=period)


def listed(client, semester: Semester) -> list[str]:
    return [p["label"] for p in client.get(f"/api/semesters/{semester.id}/non-teaching-periods").json()]


def test_period_is_added_listed_and_logged(client, session, started):
    response = add(client, started, ARMISTICE)

    assert response.status_code == 201
    period = response.json()
    assert period == {"id": period["id"], "semester_id": started.id, **ARMISTICE}
    assert client.get(f"/api/semesters/{started.id}/non-teaching-periods").json() == [period]
    log = session.scalars(select(ChangeLog).where(ChangeLog.entity == "non_teaching_period")).one()
    assert (log.entity_id, log.action, log.details) == (period["id"], "create", ARMISTICE)


def test_periods_are_listed_by_date(client, started):
    add(client, started, MIDTERMS)
    add(client, started, ARMISTICE)

    assert listed(client, started) == ["Dan primirja", "Prva kolokvijumska nedelja"]


def test_no_classes_on_a_non_teaching_day(client, started):
    add(client, started, ARMISTICE)

    schedule = week(client, started, "2026-11-11")

    assert slots(schedule) == [
        ("2026-11-09", 0, 0),
        ("2026-11-10", 1, 0),
        ("2026-11-10", 1, 2),
        ("2026-11-12", 3, 4),
        ("2026-11-13", 4, 10),
    ]
    assert [day["non_teaching"] for day in schedule["week"]["days"]] == [None, None, "Dan primirja", None, None]
    assert all(day["in_semester"] for day in schedule["week"]["days"])


def test_no_classes_in_a_non_teaching_week_and_other_weeks_are_unchanged(client, started):
    add(client, started, MIDTERMS)

    assert week(client, started, "2026-11-23")["placements"] == []
    assert len(week(client, started, "2026-11-16")["placements"]) == 6
    assert len(week(client, started, "2026-11-30")["placements"]) == 6


def test_typical_week_ignores_non_teaching_periods(client, started):
    add(client, started, MIDTERMS)

    assert len(client.get(f"/api/semesters/{started.id}/schedule").json()["placements"]) == 6


def test_period_may_cover_the_first_and_the_last_day_of_the_semester(client, started):
    assert add(client, started, {"from_date": START, "to_date": START, "label": "Prvi dan"}).status_code == 201
    assert add(client, started, {"from_date": END, "to_date": END, "label": "Poslednji dan"}).status_code == 201


@pytest.mark.parametrize(
    ("from_date", "to_date"),
    [("2026-10-06", "2026-10-08"), ("2027-01-12", "2027-01-13"), ("2026-09-01", "2026-09-02"), ("2026-10-01", "2027-02-01")],
)
def test_period_outside_the_semester_is_refused(client, started, from_date, to_date):
    response = add(client, started, {"from_date": from_date, "to_date": to_date, "label": "Raspust"})

    assert response.status_code == 422
    assert response.json()["detail"] == "Period mora da bude između prvog i poslednjeg dana nastave."
    assert listed(client, started) == []


def test_first_day_must_not_be_after_the_last(client, started):
    response = add(client, started, {"from_date": "2026-11-12", "to_date": "2026-11-11", "label": "Raspust"})

    assert response.status_code == 422
    assert response.json()["detail"] == "Prvi dan perioda mora da bude pre poslednjeg."


@pytest.mark.parametrize(
    ("from_date", "to_date"),
    [
        ("2026-11-20", "2026-11-23"),
        ("2026-11-29", "2026-12-02"),
        ("2026-11-25", "2026-11-25"),
        ("2026-11-20", "2026-12-02"),
    ],
)
def test_period_that_overlaps_another_is_refused(client, started, from_date, to_date):
    add(client, started, MIDTERMS)

    response = add(client, started, {"from_date": from_date, "to_date": to_date, "label": "Raspust"})

    assert response.status_code == 422
    assert response.json()["detail"] == "Period se preklapa sa periodom „Prva kolokvijumska nedelja”."


def test_periods_may_touch(client, started):
    add(client, started, MIDTERMS)

    assert add(client, started, {"from_date": "2026-11-30", "to_date": "2026-11-30", "label": "Dan posle"}).status_code == 201
    assert add(client, started, {"from_date": "2026-11-22", "to_date": "2026-11-22", "label": "Dan pre"}).status_code == 201


@pytest.mark.parametrize("label", ["", "   ", None])
def test_period_needs_a_label(client, started, label):
    assert add(client, started, {**ARMISTICE, "label": label}).status_code == 422


def test_semester_that_is_not_started_has_no_periods(client, winter):
    response = add(client, winter, ARMISTICE)

    assert response.status_code == 409
    assert response.json()["detail"] == "Semestar nije pokrenut, pa nema neradne periode."
    assert client.get(f"/api/semesters/{winter.id}/non-teaching-periods").json() == []


def test_period_can_be_changed_and_the_change_is_logged(client, session, started):
    period = add(client, started, ARMISTICE).json()

    response = client.patch(f"/api/non-teaching-periods/{period['id']}", json={"to_date": "2026-11-12"})

    assert response.status_code == 200
    assert response.json() == {**period, "to_date": "2026-11-12"}
    assert len(week(client, started, "2026-11-11")["placements"]) == 4
    log = session.scalars(select(ChangeLog).where(ChangeLog.action == "update")).one()
    assert log.details == {"from": ARMISTICE, "to": {**ARMISTICE, "to_date": "2026-11-12"}}


def test_period_does_not_overlap_itself_when_it_is_changed(client, started):
    period = add(client, started, MIDTERMS).json()

    response = client.patch(f"/api/non-teaching-periods/{period['id']}", json={"from_date": "2026-11-24"})

    assert response.status_code == 200


def test_changed_period_is_checked_like_a_new_one(client, started):
    add(client, started, MIDTERMS)
    period = add(client, started, ARMISTICE).json()
    url = f"/api/non-teaching-periods/{period['id']}"

    assert client.patch(url, json={"to_date": "2026-11-23"}).status_code == 422
    assert client.patch(url, json={"from_date": "2026-10-01"}).status_code == 422
    assert client.patch(url, json={"from_date": "2026-11-12"}).status_code == 422
    assert client.patch(url, json={"label": " "}).status_code == 422
    assert client.get(f"/api/semesters/{started.id}/non-teaching-periods").json()[0] == period


def test_period_can_be_deleted_and_classes_return(client, session, started):
    period = add(client, started, ARMISTICE).json()

    response = client.delete(f"/api/non-teaching-periods/{period['id']}")

    assert response.status_code == 204
    assert listed(client, started) == []
    assert len(week(client, started, "2026-11-11")["placements"]) == 6
    log = session.scalars(select(ChangeLog).where(ChangeLog.action == "delete")).one()
    assert (log.entity_id, log.details) == (period["id"], ARMISTICE)


def test_unknown_period_and_semester_are_not_found(client, started):
    assert client.patch("/api/non-teaching-periods/0", json={"label": "Raspust"}).status_code == 404
    assert client.delete("/api/non-teaching-periods/0").status_code == 404
    assert client.get("/api/semesters/0/non-teaching-periods").status_code == 404
    assert client.post("/api/semesters/0/non-teaching-periods", json=ARMISTICE).status_code == 404


def test_semester_with_periods_cannot_be_stopped(client, started):
    add(client, started, ARMISTICE)
    add(client, started, MIDTERMS)

    response = client.delete(f"/api/semesters/{started.id}/start")

    assert response.status_code == 409
    assert response.json()["detail"] == (
        "Pokretanje ne može da se poništi dok semestar ima podatke vezane za datume: neradni periodi (2)."
    )
    assert client.get("/api/semesters").json()[0]["start_date"] == START


def test_semester_can_be_stopped_once_its_periods_are_deleted(client, started):
    period = add(client, started, ARMISTICE).json()
    client.delete(f"/api/non-teaching-periods/{period['id']}")

    assert client.delete(f"/api/semesters/{started.id}/start").status_code == 200


def test_deleting_a_semester_deletes_its_periods(client, session, started):
    add(client, started, ARMISTICE)
    session.expire_all()

    session.delete(session.get(Semester, started.id))
    session.flush()

    assert session.scalars(select(NonTeachingPeriod)).all() == []


def test_database_refuses_a_reversed_period(session, started):
    session.add(
        NonTeachingPeriod(semester_id=started.id, from_date="2026-11-12", to_date="2026-11-11", label="Raspust")
    )

    with pytest.raises(IntegrityError):
        session.flush()
