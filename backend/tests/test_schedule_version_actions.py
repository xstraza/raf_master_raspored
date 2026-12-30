"""Radnje nad verzijom rasporeda: preimenovanje, kopiranje, konačna verzija i brisanje."""

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.importing.convert import convert
from app.importing.loader import load
from app.importing.schedule_reader import parse_schedule
from app.models import ChangeLog, GenerationRun, Placement, ScheduleOrigin, ScheduleStatus, ScheduleVersion
from tests.test_schedule_import import RECORDS, ROWS, YEAR


@pytest.fixture
def final(session: Session) -> ScheduleVersion:
    """Konačna verzija uvezenog rasporeda, sa šest časova."""
    load(session, parse_schedule(convert(ROWS, RECORDS)[0]), YEAR)
    return session.scalars(select(ScheduleVersion)).one()


def copy_of(client, version: ScheduleVersion, **body) -> dict:
    response = client.post(f"/api/schedule-versions/{version.id}/copy", json=body)
    assert response.status_code == 201, response.text
    return response.json()


def patch(client, version_id: int, **body):
    return client.patch(f"/api/schedule-versions/{version_id}", json=body)


def spots(session: Session, version_id: int) -> set[tuple]:
    placements = session.scalars(select(Placement).where(Placement.schedule_version_id == version_id))
    return {(p.class_session_id, p.day, p.start_slot, p.room_id, p.locked) for p in placements}


def logs(session: Session) -> list[tuple]:
    rows = session.scalars(select(ChangeLog).where(ChangeLog.entity == "schedule_version").order_by(ChangeLog.id))
    return [(log.action, log.subject, log.details) for log in rows]


def start(client, version: ScheduleVersion) -> None:
    body = {"start_date": "2026-10-05", "end_date": "2027-01-15"}
    assert client.post(f"/api/semesters/{version.semester_id}/start", json=body).status_code == 200


# Kopiranje


def test_copy_is_a_draft_with_the_same_placements_and_locks(client, session, final):
    locked = final.placements[0]
    locked.locked = True
    session.flush()

    body = copy_of(client, final)

    assert body | {"created_at": None} == {
        "id": body["id"],
        "name": f"{final.name} (kopija)",
        "status": "draft",
        "origin": "copy",
        "created_at": None,
        "placements": 6,
    }
    assert body["id"] != final.id
    assert spots(session, body["id"]) == spots(session, final.id)
    assert sum(1 for spot in spots(session, body["id"]) if spot[4]) == 1
    # Smeštaji kopije su novi redovi, pa izmena kopije ne dira izvor.
    own = set(session.scalars(select(Placement.id).where(Placement.schedule_version_id == body["id"])))
    assert own.isdisjoint({placement.id for placement in final.placements})
    session.refresh(final)
    assert final.status is ScheduleStatus.FINAL
    assert logs(session) == [("create", f"{final.name} (kopija)", {"copied_from": final.name, "placed": 6})]


def test_copy_takes_the_given_name(client, final):
    assert copy_of(client, final, name="  Za probu  ")["name"] == "Za probu"


def test_copy_of_a_long_name_still_fits(client, session, final):
    final.name = "N" * 255
    session.flush()

    name = copy_of(client, final)["name"]

    assert (len(name), name.endswith(" (kopija)")) == (255, True)


def test_copy_of_unknown_version_is_not_found(client):
    assert client.post("/api/schedule-versions/999999/copy", json={}).status_code == 404


# Preimenovanje


def test_version_is_renamed(client, session, final):
    response = patch(client, final.id, name="  Zimski, prva verzija ")

    assert response.status_code == 200
    assert (response.json()["name"], response.json()["status"]) == ("Zimski, prva verzija", "final")
    assert logs(session) == [
        ("update", "Zimski, prva verzija", {"from": {"name": "Trenutni raspored"}, "to": {"name": "Zimski, prva verzija"}})
    ]


def test_same_name_leaves_no_record(client, session, final):
    assert patch(client, final.id, name=final.name).status_code == 200
    assert logs(session) == []


@pytest.mark.parametrize("body", [{"name": ""}, {"name": "   "}, {"name": "N" * 256}, {"status": "arhivirana"}, {"origin": "manual"}])
def test_invalid_change_is_rejected(client, final, body):
    assert patch(client, final.id, **body).status_code == 422


def test_unknown_version_is_not_found(client):
    assert patch(client, 999999, name="Ime").status_code == 404
    assert client.delete("/api/schedule-versions/999999").status_code == 404


def test_final_version_of_a_started_semester_can_be_renamed(client, final):
    start(client, final)

    assert patch(client, final.id, name="Važeći raspored").status_code == 200


# Konačna verzija


def test_draft_becomes_final_and_the_old_final_becomes_a_draft(client, session, final):
    draft = copy_of(client, final)

    response = patch(client, draft["id"], status="final")

    assert response.status_code == 200
    assert response.json()["status"] == "final"
    session.refresh(final)
    assert final.status is ScheduleStatus.DRAFT
    listed = client.get(f"/api/semesters/{final.semester_id}/schedule-versions").json()
    assert [(row["id"], row["status"]) for row in listed] == [(draft["id"], "final"), (final.id, "draft")]
    assert client.get(f"/api/semesters/{final.semester_id}/schedule").json()["version"]["id"] == draft["id"]
    assert logs(session)[-1] == ("update", draft["name"], {"from": {"status": "draft"}, "to": {"status": "final"}})


def test_final_version_can_go_back_to_a_draft(client, session, final):
    response = patch(client, final.id, status="draft")

    assert response.status_code == 200
    assert response.json()["status"] == "draft"
    assert client.get(f"/api/semesters/{final.semester_id}/schedule").json()["version"] is None


def test_version_with_a_hard_violation_cannot_become_final(client, session, final):
    draft = copy_of(client, final)
    # Dva časa utorkom drži isti nastavnik u istoj učionici. Pomeren jedan u drugi, preklapaju se.
    first, second = session.scalars(
        select(Placement).where(Placement.schedule_version_id == draft["id"], Placement.day == 1).order_by(Placement.start_slot)
    ).all()
    second.start_slot = first.start_slot + 1
    session.flush()

    response = patch(client, draft["id"], status="final", name="Sa greškom")

    assert response.status_code == 409
    assert response.json()["detail"] == "Verzija ima prekršena tvrda ograničenja (4), pa ne može da bude konačna."
    session.expire_all()
    assert session.get(ScheduleVersion, draft["id"]).status is ScheduleStatus.DRAFT
    assert session.get(ScheduleVersion, final.id).status is ScheduleStatus.FINAL


def test_final_version_of_a_started_semester_stays_final(client, session, final):
    draft = copy_of(client, final)
    start(client, final)

    promoted = patch(client, draft["id"], status="final")
    demoted = patch(client, final.id, status="draft")

    assert (promoted.status_code, demoted.status_code) == (409, 409)
    assert promoted.json()["detail"] == "Semestar je pokrenut, pa se konačna verzija ne menja."
    session.expire_all()
    assert session.get(ScheduleVersion, final.id).status is ScheduleStatus.FINAL
    assert session.get(ScheduleVersion, draft["id"]).status is ScheduleStatus.DRAFT


# Brisanje


def test_draft_is_deleted_with_its_placements(client, session, final):
    draft = copy_of(client, final, name="Višak")

    response = client.delete(f"/api/schedule-versions/{draft['id']}")

    assert response.status_code == 204
    assert session.scalars(select(ScheduleVersion.id)).all() == [final.id]
    assert spots(session, draft["id"]) == set()
    assert len(spots(session, final.id)) == 6
    assert logs(session)[-1] == ("delete", "Višak", {"placed": 6})


def test_final_version_is_not_deleted(client, session, final):
    response = client.delete(f"/api/schedule-versions/{final.id}")

    assert response.status_code == 409
    assert session.get(ScheduleVersion, final.id) is not None


def test_run_outlives_the_version_it_made(client, session, final):
    draft = copy_of(client, final)
    run = GenerationRun(semester_id=final.semester_id, schedule_version_id=draft["id"], settings={})
    session.add(run)
    session.flush()

    assert client.delete(f"/api/schedule-versions/{draft['id']}").status_code == 204

    body = client.get(f"/api/generation-runs/{run.id}").json()
    assert body["schedule_version"] is None


def test_copy_carries_the_origin(session, client, final):
    draft = copy_of(client, final)

    assert session.get(ScheduleVersion, draft["id"]).origin is ScheduleOrigin.COPY
