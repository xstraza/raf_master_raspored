"""Raspored po nedeljama sa datumima. Raspored je iz primera u test_schedule_import."""

import datetime

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.dated import week_start
from app.importing.convert import convert
from app.importing.loader import load
from app.importing.schedule_reader import parse_schedule
from app.models import Semester, Term
from tests.test_schedule_import import RECORDS, ROWS, YEAR

# Časovi iz primera: ponedeljak 0, utorak 0 i 2, sreda 8, četvrtak 4, petak 10.
# Nastava počinje u sredu 7. 10. 2026. i završava se u utorak 12. 1. 2027.
START, END = "2026-10-07", "2027-01-12"


@pytest.fixture
def winter(session: Session) -> Semester:
    load(session, parse_schedule(convert(ROWS, RECORDS)[0]), YEAR)
    return session.scalars(select(Semester).where(Semester.term == Term.WINTER)).one()


@pytest.fixture
def started(client, winter: Semester) -> Semester:
    response = client.post(f"/api/semesters/{winter.id}/start", json={"start_date": START, "end_date": END})
    assert response.status_code == 200
    return winter


def week(client, semester: Semester, day: str) -> dict:
    response = client.get(f"/api/semesters/{semester.id}/schedule", params={"week": day})
    assert response.status_code == 200
    return response.json()


def slots(schedule: dict) -> list[tuple[str, int, int]]:
    return [(p["date"], p["day"], p["start_slot"]) for p in schedule["placements"]]


@pytest.mark.parametrize(
    ("day", "monday"),
    [("2026-10-05", "2026-10-05"), ("2026-10-07", "2026-10-05"), ("2026-10-11", "2026-10-05"), ("2026-10-12", "2026-10-12")],
)
def test_week_starts_on_monday(day, monday):
    assert week_start(datetime.date.fromisoformat(day)) == datetime.date.fromisoformat(monday)


def test_full_week_has_every_class_on_its_date(client, started):
    schedule = week(client, started, "2026-10-12")

    assert slots(schedule) == [
        ("2026-10-12", 0, 0),
        ("2026-10-13", 1, 0),
        ("2026-10-13", 1, 2),
        ("2026-10-14", 2, 8),
        ("2026-10-15", 3, 4),
        ("2026-10-16", 4, 10),
    ]


def test_any_day_of_the_week_selects_that_week(client, started):
    asked_on_thursday = week(client, started, "2026-10-15")

    assert asked_on_thursday == week(client, started, "2026-10-12")
    assert asked_on_thursday["week"]["start"] == "2026-10-12"


def test_week_lists_working_days_with_dates(client, started):
    schedule = week(client, started, "2026-10-12")

    assert schedule["week"]["days"] == [
        {"day": day, "date": f"2026-10-{12 + day}", "in_semester": True, "non_teaching": None}
        for day in range(5)
    ]


def test_first_week_has_no_classes_before_the_first_day(client, started):
    schedule = week(client, started, START)

    assert slots(schedule) == [("2026-10-07", 2, 8), ("2026-10-08", 3, 4), ("2026-10-09", 4, 10)]
    assert [day["in_semester"] for day in schedule["week"]["days"]] == [False, False, True, True, True]


def test_last_week_has_no_classes_after_the_last_day(client, started):
    schedule = week(client, started, END)

    assert slots(schedule) == [("2027-01-11", 0, 0), ("2027-01-12", 1, 0), ("2027-01-12", 1, 2)]
    assert [day["in_semester"] for day in schedule["week"]["days"]] == [True, True, False, False, False]


@pytest.mark.parametrize("day", ["2026-09-28", "2027-01-18", "2030-05-01"])
def test_week_outside_the_semester_is_empty_and_not_an_error(client, started, day):
    schedule = week(client, started, day)

    assert schedule["placements"] == []
    assert not any(day["in_semester"] for day in schedule["week"]["days"])
    assert schedule["version"] is not None


def test_class_in_a_week_keeps_everything_the_grid_shows(client, started):
    typical = client.get(f"/api/semesters/{started.id}/schedule").json()["placements"]
    dated = week(client, started, "2026-10-12")["placements"]

    assert [{**p, "date": None} for p in dated] == typical


def test_typical_week_has_no_dates(client, started):
    schedule = client.get(f"/api/semesters/{started.id}/schedule").json()

    assert schedule["week"] is None
    assert len(schedule["placements"]) == 6
    assert all(p["date"] is None for p in schedule["placements"])


def test_week_of_a_semester_that_is_not_started_is_refused(client, winter):
    response = client.get(f"/api/semesters/{winter.id}/schedule", params={"week": "2026-10-12"})

    assert response.status_code == 409
    assert response.json()["detail"] == "Semestar nije pokrenut, pa raspored nema datume."


def test_week_must_be_a_date(client, started):
    assert client.get(f"/api/semesters/{started.id}/schedule", params={"week": "42"}).status_code == 422


def test_week_of_a_semester_without_a_final_version_cannot_be_asked_for(client, session, winter):
    summer = session.scalars(select(Semester).where(Semester.term == Term.SUMMER)).one()

    assert client.get(f"/api/semesters/{summer.id}/schedule", params={"week": "2027-03-01"}).status_code == 409
