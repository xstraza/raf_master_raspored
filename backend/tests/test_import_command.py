"""Uvoz iz komandne linije."""

import datetime
from pathlib import Path

import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.importing.__main__ import main
from app.models import Semester, Teacher, TeacherTitle, Term

SAMPLE = Path(__file__).parent / "data" / "raspodela_primer.json"


@pytest.fixture
def session_factory(session: Session):
    """Komanda dobija test sesiju. Njen commit ostaje unutar transakcije testa."""
    return lambda: _Unclosed(session)


class _Unclosed:
    def __init__(self, session: Session):
        self.session = session

    def __enter__(self) -> Session:
        return self.session

    def __exit__(self, *exc) -> None:
        return None


def test_imports_file_and_prints_report(session, session_factory, capsys):
    exit_code = main([str(SAMPLE), "--academic-year", "2026/27"], session_factory)

    output = capsys.readouterr().out
    assert exit_code == 0
    assert "Uvezeno: 4 nastavnika, 4 studijskih programa, 5 predmeta." in output
    assert "2026/27 zimski: 9 raspodela, 10 časova" in output
    assert "2026/27 letnji: 2 raspodela, 3 časova" in output
    assert "Upozorenja (1):" in output
    assert "Baze podataka" in output
    assert session.scalar(select(func.count()).select_from(Teacher)) == 4


def test_reports_errors_and_fails(session, session_factory, tmp_path, capsys):
    path = tmp_path / "raspodela.json"
    path.write_text("[{}]", encoding="utf-8")

    exit_code = main([str(path), "--academic-year", "2026/27"], session_factory)

    captured = capsys.readouterr()
    assert exit_code == 1
    assert "Uvoz nije uspeo" in captured.err
    assert "greška: Zapis 1: polje id nedostaje." in captured.err
    assert captured.out == ""
    assert session.scalar(select(func.count()).select_from(Teacher)) == 0


def test_academic_year_must_look_like_a_school_year(session_factory, capsys):
    with pytest.raises(SystemExit) as raised:
        main([str(SAMPLE), "--academic-year", "2026"], session_factory)

    assert raised.value.code == 2
    assert "školska godina se piše kao 2026/27" in capsys.readouterr().err


@pytest.fixture
def started(session, session_factory, capsys) -> Semester:
    """Uvezen primer čiji je zimski semestar pokrenut, i nastavnik koga u fajlu nema."""
    main([str(SAMPLE), "--academic-year", "2026/27"], session_factory)
    capsys.readouterr()
    winter = session.scalars(select(Semester).where(Semester.term == Term.WINTER)).one()
    winter.start_date, winter.end_date = datetime.date(2026, 10, 5), datetime.date(2027, 1, 15)
    session.add(Teacher(first_name="Ručno", last_name="Unet", title=TeacherTitle.TEACHER))
    session.flush()
    return winter


def test_import_is_refused_while_a_semester_is_started(session, session_factory, started, capsys):
    exit_code = main([str(SAMPLE), "--academic-year", "2026/27"], session_factory)

    captured = capsys.readouterr()
    assert exit_code == 1
    assert captured.out == ""
    assert "Uvoz nije izvršen. Ništa nije izmenjeno." in captured.err
    assert "Pokrenut semestar: 2026/27 zimski." in captured.err
    assert "--force" in captured.err
    assert session.scalar(select(func.count()).select_from(Teacher)) == 5
    assert session.get(Semester, started.id).start_date == datetime.date(2026, 10, 5)


def test_file_with_errors_is_reported_as_such_while_a_semester_is_started(session_factory, started, tmp_path, capsys):
    path = tmp_path / "raspodela.json"
    path.write_text("[{}]", encoding="utf-8")

    exit_code = main([str(path), "--academic-year", "2026/27"], session_factory)

    # Fajl sa greškama se odbija zbog grešaka, kao i do sada.
    assert exit_code == 1
    assert "Uvoz nije uspeo" in capsys.readouterr().err


def test_force_imports_over_a_started_semester(session, session_factory, started, capsys):
    exit_code = main([str(SAMPLE), "--academic-year", "2026/27", "--force"], session_factory)

    assert exit_code == 0
    assert "Uvezeno: 4 nastavnika" in capsys.readouterr().out
    assert session.scalar(select(func.count()).select_from(Teacher)) == 4
    assert session.scalars(select(Semester.start_date)).all() == [None, None]


def test_import_works_again_after_the_semester_is_stopped(session, session_factory, started, capsys):
    started.start_date, started.end_date = None, None
    session.flush()

    assert main([str(SAMPLE), "--academic-year", "2026/27"], session_factory) == 0
    assert session.scalar(select(func.count()).select_from(Teacher)) == 4
