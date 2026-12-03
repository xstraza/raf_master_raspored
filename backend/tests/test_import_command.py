"""Uvoz iz komandne linije."""

from pathlib import Path

import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.importing.__main__ import main
from app.models import Teacher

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
