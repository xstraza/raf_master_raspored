"""Uvoz raspodele iz komandne linije.

    python -m app.importing data/raspored.json --academic-year 2026/27

Briše postojeće podatke (osim korisničkih naloga i evidencije izmena) i učitava fajl. Fajl je raspored
sa časovima i terminima, ili samo raspodela nastave.

Dok je neki semestar pokrenut, uvoz se odbija: obrisao bi događaje i izmene termina,
kojih nema ni u jednom fajlu. Sa --force se ipak izvršava.
"""

import argparse
import re
import sys
from collections.abc import Callable, Sequence
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app import audit
from app.importing.data import ImportFileError
from app.importing.loader import ImportReport, load
from app.importing.schedule_reader import read_import_file
from app.models import Semester, Term

TERM_NAMES = {Term.WINTER: "zimski", Term.SUMMER: "letnji"}


def academic_year(value: str) -> str:
    if not re.fullmatch(r"\d{4}/\d{2}", value):
        raise argparse.ArgumentTypeError("školska godina se piše kao 2026/27")
    return value


def main(argv: Sequence[str] | None = None, session_factory: Callable[[], Session] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m app.importing", description="Uvoz raspodele nastave.")
    parser.add_argument("path", type=Path, help="JSON fajl sa rasporedom ili raspodelom")
    parser.add_argument("--academic-year", type=academic_year, required=True, help="na primer 2026/27")
    parser.add_argument("--force", action="store_true", help="uvezi i kad je neki semestar pokrenut")
    arguments = parser.parse_args(argv)

    if session_factory is None:
        from app.db import SessionLocal

        session_factory = SessionLocal

    try:
        data = read_import_file(arguments.path)
        with session_factory() as session:
            started = [] if arguments.force else started_semesters(session)
            if started:
                print("Uvoz nije izvršen. Ništa nije izmenjeno.", file=sys.stderr)
                print(f"  Pokrenut semestar: {', '.join(started)}.", file=sys.stderr)
                print("  Uvoz briše sve podatke, i događaje i izmene termina tog semestra.", file=sys.stderr)
                print("  Ako to zaista treba, ponovite komandu sa --force.", file=sys.stderr)
                return 1
            report = load(session, data, arguments.academic_year)
            log_import(session, report, arguments)
            session.commit()
    except ImportFileError as error:
        print("Uvoz nije uspeo. Ništa nije izmenjeno.", file=sys.stderr)
        for message in error.errors:
            print(f"  greška: {message}", file=sys.stderr)
        return 1

    print_report(report, arguments.academic_year)
    return 0


def log_import(session: Session, report: ImportReport, arguments: argparse.Namespace) -> None:
    """Uvoz briše i ponovo numeriše podatke, pa raniji zapisi posle njega pokazuju na stare identifikatore."""
    details = {
        "academic_year": arguments.academic_year,
        "forced": arguments.force,
        "teachers": report.teachers,
        "study_programs": report.study_programs,
        "courses": report.courses,
        "class_sessions": sum(report.class_sessions.values()),
        "placements": report.placements,
        "rooms": report.rooms,
        "student_groups": report.student_groups,
        "warnings": len(report.warnings),
    }
    audit.record(session, "import", None, "import", details, subject=arguments.path.name)


def started_semesters(session: Session) -> list[str]:
    """Nazivi pokrenutih semestara, na primer "2026/27 zimski"."""
    semesters = session.scalars(
        select(Semester).where(Semester.start_date.is_not(None)).order_by(Semester.academic_year, Semester.id)
    )
    return [f"{semester.academic_year} {TERM_NAMES[semester.term]}" for semester in semesters]


def print_report(report: ImportReport, year: str) -> None:
    print(f"Uvezeno: {report.teachers} nastavnika, {report.study_programs} studijskih programa, "
          f"{report.courses} predmeta.")
    for term in Term:
        print(f"  {year} {TERM_NAMES[term]}: {report.allocations[term]} raspodela, "
              f"{report.class_sessions[term]} časova")
    if report.placements:
        print(f"Raspored: {report.placements} smeštaja, {report.rooms} učionica, {report.student_groups} grupa.")
    if report.warnings:
        print(f"Upozorenja ({len(report.warnings)}):")
        for message in report.warnings:
            print(f"  {message}")


if __name__ == "__main__":
    sys.exit(main())
