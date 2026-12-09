"""Raspored iz CSV izvoza: pretvaranje u fajl sa rasporedom."""

import json
from pathlib import Path

import pytest

from app.importing.convert import convert, parse_group, parse_room, parse_time, split_groups, split_subject

RECORDS = json.loads((Path(__file__).parent / "data" / "raspodela_primer.json").read_text(encoding="utf-8"))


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
    assert parse_room("Kolarac 1") == ("Kolarac 1", None)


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
