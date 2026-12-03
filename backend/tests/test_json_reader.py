"""Čitač JSON fajla sa raspodelom."""

import json
from pathlib import Path

import pytest

from app.importing.data import ImportFileError
from app.importing.json_reader import read_allocation_json
from app.models import ClassType, TeacherTitle

SAMPLE = Path(__file__).parent / "data" / "raspodela_primer.json"


def record(**overrides) -> dict:
    base = {
        "id": 1,
        "teacher": {"id": 1, "email": "a@example.edu", "firstName": "ANA", "lastName": "ANIC", "title": "nastavnik"},
        "subject": {
            "id": 1,
            "name": "Algebra",
            "studyProgram": "RN",
            "semester": 1,
            "lectureHours": 2,
            "exerciseHours": 2,
            "practicumHours": None,
            "mandatory": "obavezan",
            "lectureSessions": 1,
            "exerciseSessions": 1,
        },
        "classType": "predavanja",
        "sessionCount": 1,
    }
    return base | overrides


def write(tmp_path: Path, content) -> Path:
    path = tmp_path / "raspodela.json"
    path.write_text(json.dumps(content), encoding="utf-8")
    return path


def errors_for(tmp_path: Path, content) -> list[str]:
    with pytest.raises(ImportFileError) as raised:
        read_allocation_json(write(tmp_path, content))
    return raised.value.errors


def test_reads_each_teacher_and_course_once():
    data = read_allocation_json(SAMPLE)

    assert len(data.teachers) == 4
    assert len(data.courses) == 5
    assert len(data.allocations) == 11


def test_translates_source_values():
    data = read_allocation_json(SAMPLE)
    teachers = {t.external_id: t for t in data.teachers}
    courses = {c.external_id: c for c in data.courses}

    assert teachers[1].title is TeacherTitle.TEACHER
    assert teachers[2].title is TeacherTitle.ASSISTANT
    assert courses[11].mandatory is True
    assert courses[12].mandatory is False
    assert courses[12].practicum_hours == 0
    assert courses[11].practicum_hours is None
    assert {a.class_type for a in data.allocations} == {ClassType.LECTURE, ClassType.EXERCISE}


def test_names_are_not_left_in_capitals():
    teachers = {t.external_id: t for t in read_allocation_json(SAMPLE).teachers}

    assert (teachers[1].first_name, teachers[1].last_name) == ("Petar", "Petrovic")
    assert teachers[4].first_name == "Ana-Marija"


def test_study_program_field_is_split_into_codes():
    courses = {c.external_id: c for c in read_allocation_json(SAMPLE).courses}

    assert courses[11].study_program_codes == ("RN", "RI", "SI")
    assert courses[12].study_program_codes == ("SI",)


def test_repeaters_mark_is_not_a_study_program():
    courses = {c.external_id: c for c in read_allocation_json(SAMPLE).courses}

    assert courses[13].study_program_codes == ()
    assert courses[13].for_repeaters is True
    assert courses[11].for_repeaters is False


def test_courses_with_same_name_stay_separate():
    courses = [c for c in read_allocation_json(SAMPLE).courses if c.name == "Uvod u programiranje"]

    assert sorted(c.external_id for c in courses) == [10, 14]


def test_allocation_keeps_source_identifiers():
    first = read_allocation_json(SAMPLE).allocations[1]

    assert (first.external_id, first.teacher_external_id, first.course_external_id) == (2, 2, 10)
    assert first.session_count == 2


def test_reads_file_with_byte_order_mark(tmp_path: Path):
    path = tmp_path / "raspodela.json"
    path.write_text(json.dumps([record()]), encoding="utf-8-sig")

    assert len(read_allocation_json(path).allocations) == 1


def test_missing_file_is_reported(tmp_path: Path):
    with pytest.raises(ImportFileError) as raised:
        read_allocation_json(tmp_path / "nema.json")

    assert "ne postoji" in raised.value.errors[0]


def test_invalid_json_is_reported(tmp_path: Path):
    path = tmp_path / "raspodela.json"
    path.write_text("{ nije json", encoding="utf-8")

    with pytest.raises(ImportFileError) as raised:
        read_allocation_json(path)

    assert "nije ispravan JSON" in raised.value.errors[0]


def test_file_must_be_a_list(tmp_path: Path):
    assert errors_for(tmp_path, {"zapisi": []}) == ["Očekivan je spisak zapisa o raspodeli."]


def test_missing_field_is_reported_with_record_position(tmp_path: Path):
    broken = record()
    del broken["sessionCount"]

    assert errors_for(tmp_path, [record(), broken]) == ["Zapis 2: polje sessionCount nedostaje."]


def test_unknown_values_are_reported(tmp_path: Path):
    broken = record(classType="laboratorija")
    broken["teacher"]["title"] = "dekan"
    broken["subject"]["mandatory"] = "mozda"

    errors = errors_for(tmp_path, [broken])

    assert len(errors) == 3
    assert "nepoznato zvanje „dekan”" in errors[0]
    assert "nepoznat tip nastave „laboratorija”" in errors[1]
    assert "„mozda”" in errors[2]


def test_all_errors_are_collected_before_failing(tmp_path: Path):
    errors = errors_for(tmp_path, [record(classType="x"), record(id=2, classType="y")])

    assert len(errors) == 2


def test_conflicting_definitions_of_same_course_are_reported(tmp_path: Path):
    second = record(id=2, classType="vezbe")
    second["subject"]["name"] = "Algebra 2"

    errors = errors_for(tmp_path, [record(), second])

    assert errors == ["Zapis 2 (id 2): predmet 1 je ranije naveden sa drugačijim podacima."]


def test_conflicting_definitions_of_same_teacher_are_reported(tmp_path: Path):
    second = record(id=2, classType="vezbe")
    second["teacher"]["email"] = "drugi@example.edu"

    errors = errors_for(tmp_path, [record(), second])

    assert errors == ["Zapis 2 (id 2): nastavnik 1 je ranije naveden sa drugačijim podacima."]
