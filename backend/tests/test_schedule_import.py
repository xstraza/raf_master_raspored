"""Raspored iz CSV izvoza: pretvaranje u fajl, uvoz i prikaz preko API-ja."""

import json
from pathlib import Path

import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.importing.convert import convert, parse_group, parse_room, parse_time, split_groups, split_subject
from app.importing.data import ImportFileError
from app.importing.loader import load
from app.importing.schedule_reader import parse_schedule, read_import_file
from app.models import Course, Placement, Room, ScheduleStatus, ScheduleVersion, Semester, StudentGroup, Teacher, Term

RECORDS = json.loads((Path(__file__).parent / "data" / "raspodela_primer.json").read_text(encoding="utf-8"))
YEAR = "2026/27"


def row(subject: str, teacher: str, groups: str, room: str, time: str) -> dict:
    return {"Predmet": subject, "Profesor": teacher, "Grupe": groups, "Učionica": room, "Termin": time}


ROWS = [
    row("Uvod u programiranje - Predavanja", "Petar Petrović", "101, 102", "Raf 6 (a)", "PON 09:15–12"),
    row("Uvod u programiranje - Vežbe 2", "Mila Milić", "102", "Raf 3 (u)", "UTO 11:15–13"),
    row("Uvod u programiranje - Vežbe 1", "Mila Milić", "101, OP - ponovci (RN, RI)", "Raf 3 (u)", "UTO 09:15–11"),
    row("Uvod u programiranje - Demonstracije", "Mila Milić", "101", "Raf 3 (u)", "SRE 17:15–18"),
    row("Kompajleri (Prevodioci) - Predavanja", "Jovan Jovanović", "311", "Kolarac 1", "PET 19:15–21"),
    row("Crtanje - Vežbe", "Nova Osoba", "1d1, 131", "Raf 12 (MD)", "ČET 13:15–16"),
    row("MCF 2", "Neko Drugi", "MCF", "Raf 7 (u)", "PON 17:15–21"),
]


@pytest.fixture
def content() -> dict:
    return convert(ROWS, RECORDS)[0]


def allocation(content: dict, subject: str, class_type: str) -> dict:
    return next(a for a in content["allocations"] if a["subject"]["name"] == subject and a["classType"] == class_type)


def test_csv_values_are_parsed():
    assert split_subject("Uvod u programiranje - Vežbe 4") == ("Uvod u programiranje", "vezbe", "Vežbe 4")
    assert split_subject("Engleski 3 - Predavanja i vežbe") == ("Engleski 3", "predavanja", "Predavanja i vežbe")
    assert split_groups("101, LA - ponovci (RI, SI)") == ["101", "LA - ponovci (RI, SI)"]
    assert parse_time("ČET 13:15–16") == (3, 4, 3)
    assert parse_room("Raf 3 (u)") == ("Raf 3", "računarska učionica")


def test_room_without_a_type_mark_gets_a_type_from_its_name():
    assert parse_room("Kolarac 1") == ("Kolarac 1", "amfiteatar")
    assert parse_room("Muzicki studio") == ("Muzicki studio", "Muzicki studio")
    assert parse_room(" Nordeus ") == ("Nordeus", "Nordeus")


@pytest.mark.parametrize(
    ("name", "program", "year"),
    [
        ("312", "SI", 3),
        ("201", "RN", 2),
        ("4d1a", "MD", 4),
        ("3s2", "S", 3),
        ("2sm1", "MS", None),
        ("131", None, 1),
        ("OP - ponovci", None, None),
    ],
)
def test_group_code_gives_program_and_year(name, program, year):
    assert parse_group(name) == {"name": name, "studyProgram": program, "studyYear": year}


def test_sessions_of_one_teacher_make_one_allocation(content):
    exercises = allocation(content, "Uvod u programiranje", "vezbe")

    assert exercises["id"] == 2
    assert exercises["teacher"] == {
        "id": 2,
        "email": exercises["teacher"]["email"],
        "firstName": "Mila",
        "lastName": "Milić",
        "title": "saradnik",
    }
    assert [s["label"] for s in exercises["sessions"]] == ["Demonstracije", "Vežbe 1", "Vežbe 2"]
    assert exercises["sessions"][1] == {
        "label": "Vežbe 1",
        "groups": ["101", "OP - ponovci (RN, RI)"],
        "room": "Raf 3",
        "day": 1,
        "startSlot": 0,
        "durationSlots": 2,
        "time": "UTO 09:15–11",
    }


def test_matched_subject_keeps_csv_name_and_takes_data_from_allocation(content):
    subject = allocation(content, "Kompajleri (Prevodioci)", "predavanja")["subject"]

    assert (subject["id"], subject["studyProgram"], subject["semester"]) == (12, "SI", 5)
    assert (subject["lectureSessions"], subject["exerciseSessions"]) == (1, 0)


def test_unmatched_teacher_and_subject_have_no_id(content):
    drawing = allocation(content, "Crtanje", "vezbe")
    notes = convert(ROWS, RECORDS)[1]

    assert drawing["id"] is None
    assert drawing["teacher"] == {
        "id": None,
        "email": None,
        "firstName": "Nova",
        "lastName": "Osoba",
        "title": "saradnik",
    }
    assert drawing["subject"] | {"eLearning": None} == {
        "id": None,
        "name": "Crtanje",
        "studyProgram": "MD",
        "semester": 1,
        "lectureHours": 0,
        "exerciseHours": 3,
        "practicumHours": None,
        "mandatory": None,
        "lectureSessions": 0,
        "exerciseSessions": 1,
        "eLearning": None,
    }
    assert notes == ["Nastavnik „Nova Osoba” nije u raspodeli.", "Predmet „Crtanje” nije u raspodeli."]


def test_excluded_rows_leave_no_trace(content):
    assert "MCF" not in [g["name"] for g in content["groups"]]
    assert [r["name"] for r in content["rooms"]] == ["Kolarac 1", "Raf 3", "Raf 6", "Raf 12"]
    assert sum(a["sessionCount"] for a in content["allocations"]) == 6


def test_alias_points_a_csv_subject_to_an_allocation_subject():
    content, notes = convert(ROWS, RECORDS, {"Crtanje": 14})

    assert allocation(content, "Crtanje", "vezbe")["subject"]["id"] == 14
    assert notes == ["Nastavnik „Nova Osoba” nije u raspodeli."]


def count(session: Session, model) -> int:
    return session.scalar(select(func.count()).select_from(model))


def test_import_writes_rooms_groups_and_final_schedule(session: Session, content):
    report = load(session, parse_schedule(content), YEAR)

    assert (report.rooms, report.student_groups, report.placements) == (4, 6, 6)
    assert report.allocations == {Term.WINTER: 4, Term.SUMMER: 0}
    assert report.warnings == []
    assert count(session, Room) == 4
    assert count(session, Placement) == 6

    version = session.scalars(select(ScheduleVersion)).one()
    assert (version.name, version.status, version.semester.term) == ("Trenutni raspored", ScheduleStatus.FINAL, Term.WINTER)

    groups = {g.name: g for g in session.scalars(select(StudentGroup))}
    assert (groups["101"].study_program.code, groups["101"].study_year) == ("RN", 1)
    assert groups["OP - ponovci (RN, RI)"].study_program is None

    placement = session.scalars(select(Placement).join(Room).where(Room.name == "Raf 12")).one()
    assert (placement.day, placement.start_slot, placement.class_session.duration_slots) == (3, 4, 3)
    assert sorted(g.name for g in placement.class_session.student_groups) == ["131", "1d1"]


def test_room_capacity_is_the_most_groups_it_holds_in_one_session(session: Session, content):
    load(session, parse_schedule(content), YEAR)

    capacity = {room.name: room.capacity for room in session.scalars(select(Room))}
    # Raf 3 ima časove sa jednom i sa dve grupe, a Kolarac 1 samo sa jednom.
    assert capacity == {"Raf 6": 2, "Raf 3": 2, "Raf 12": 2, "Kolarac 1": 1}
    assert {group.size for group in session.scalars(select(StudentGroup))} == {1}


def test_session_requires_the_type_of_the_room_it_is_in(session: Session, content):
    load(session, parse_schedule(content), YEAR)

    required = {
        (p.room.name, p.day): p.class_session.required_room_type for p in session.scalars(select(Placement))
    }
    assert required == {
        ("Raf 6", 0): "amfiteatar",
        ("Raf 3", 1): "računarska učionica",
        ("Raf 3", 2): "računarska učionica",
        ("Raf 12", 3): "MD",
        ("Kolarac 1", 4): "amfiteatar",
    }


def test_imported_schedule_fits_its_rooms(session: Session, content):
    load(session, parse_schedule(content), YEAR)

    placements = session.scalars(select(Placement)).all()
    assert placements
    for placement in placements:
        groups = placement.class_session.student_groups
        assert sum(group.size for group in groups) <= placement.room.capacity
        assert placement.class_session.required_room_type == placement.room.room_type


def test_session_in_a_room_without_type_requires_the_type_of_its_class(session: Session, content):
    next(room for room in content["rooms"] if room["name"] == "Kolarac 1")["type"] = None

    load(session, parse_schedule(content), YEAR)

    placement = session.scalars(select(Placement).join(Room).where(Room.name == "Kolarac 1")).one()
    assert placement.class_session.required_room_type == "amfiteatar"


def test_records_without_id_are_stored_without_external_id(session: Session, content):
    load(session, parse_schedule(content), YEAR)

    teacher = session.scalars(select(Teacher).where(Teacher.last_name == "Osoba")).one()
    course = session.scalars(select(Course).where(Course.name == "Crtanje")).one()
    assert teacher.external_id is None
    assert (course.external_id, course.mandatory) == (None, None)


def test_session_in_unknown_room_or_outside_the_grid_is_an_error(session: Session, content):
    broken = allocation(content, "Crtanje", "vezbe")["sessions"][0]
    broken["room"] = "Nepostojeća"
    broken["startSlot"] = 11

    with pytest.raises(ImportFileError) as raised:
        load(session, parse_schedule(content), YEAR)

    assert raised.value.errors == [
        "Raspodela („Crtanje”): učionica „Nepostojeća” ne postoji.",
        "Raspodela („Crtanje”): termin izlazi iz mreže od 12 slotova dnevno.",
    ]


def test_file_shape_decides_which_reader_is_used(tmp_path, content):
    schedule = tmp_path / "raspored.json"
    schedule.write_text(json.dumps(content), encoding="utf-8")
    allocations = tmp_path / "raspodela.json"
    allocations.write_text(json.dumps(RECORDS), encoding="utf-8")

    assert read_import_file(schedule).term is Term.WINTER
    assert read_import_file(allocations).term is None
    assert len(read_import_file(allocations).allocations) == len(RECORDS)


def test_schedule_file_without_required_parts_is_rejected():
    with pytest.raises(ImportFileError) as raised:
        parse_schedule({"term": "zimski", "rooms": []})

    assert raised.value.errors == ["Fajl: polje groups nedostaje.", "Fajl: polje allocations nedostaje."]


def winter(session: Session) -> int:
    return session.scalars(select(Semester.id).where(Semester.term == Term.WINTER)).one()


def test_api_returns_final_schedule_with_grid(session: Session, client, content):
    load(session, parse_schedule(content), YEAR)

    schedule = client.get(f"/api/semesters/{winter(session)}/schedule").json()

    assert (schedule["days"], schedule["first_slot_start"]) == ([0, 1, 2, 3, 4], "09:15:00")
    assert (schedule["slots_per_day"], schedule["slot_minutes"]) == (12, 60)
    assert schedule["version"] == {"id": schedule["version"]["id"], "name": "Trenutni raspored", "status": "final"}
    first = schedule["placements"][0]
    assert first == {
        "id": first["id"],
        "class_session_id": first["class_session_id"],
        "change_id": None,
        "original_date": None,
        "day": 0,
        "start_slot": 0,
        "duration_slots": 3,
        "date": None,
        "class_type": "lecture",
        "course": first["course"],
        "teacher": {"id": first["teacher"]["id"], "first_name": "Petar", "last_name": "Petrović"},
        "room": {"id": first["room"]["id"], "name": "Raf 6"},
        "student_groups": first["student_groups"],
        "locked": False,
    }
    course = first["course"]
    assert (course["name"], course["study_semester"]) == ("Uvod u programiranje", 1)
    assert sorted(p["code"] for p in course["study_programs"]) == ["RI", "RN"]
    groups = [(g["name"], g["study_program"]["code"], g["study_year"]) for g in first["student_groups"]]
    assert groups == [("101", "RN", 1), ("102", "RN", 1)]
    assert [(p["day"], p["start_slot"]) for p in schedule["placements"]] == [(0, 0), (1, 0), (1, 2), (2, 8), (3, 4), (4, 10)]


def test_api_schedule_shows_repeaters_without_program_or_year(session: Session, client, content):
    load(session, parse_schedule(content), YEAR)

    schedule = client.get(f"/api/semesters/{winter(session)}/schedule").json()

    exercises = next(p for p in schedule["placements"] if (p["day"], p["start_slot"]) == (1, 0))
    repeaters = next(g for g in exercises["student_groups"] if g["name"] != "101")
    assert (repeaters["study_program"], repeaters["study_year"]) == (None, None)


def test_api_schedule_is_empty_without_final_version(client, imported):
    schedule = client.get(f"/api/semesters/{winter(imported)}/schedule").json()

    assert schedule["version"] is None
    assert schedule["placements"] == []


def test_api_schedule_of_unknown_semester_is_not_found(client):
    assert client.get("/api/semesters/999/schedule").status_code == 404
