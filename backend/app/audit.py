"""Evidencija izmena: jedno mesto koje upisuje zapis.

Zapis ide u istu transakciju kao izmena, pa nema izmene bez zapisa ni zapisa bez izmene.
"""

import datetime
import enum

from sqlalchemy.orm import Session

from app.models import ChangeLog, ClassSession, ClassType, Semester, Teacher

# Ključ sesije pod kojim prijava (#10) upisuje korisnika koji šalje zahtev.
USER_ID = "user_id"

# Podatak pod ovakvim ključem ne ide u evidenciju.
SECRET_WORDS = ("password", "token", "secret", "cookie", "authorization", "credential")
REMOVED = "[uklonjeno]"

SUBJECT_LENGTH = 255
CLASS_TYPES = {ClassType.LECTURE: "predavanja", ClassType.EXERCISE: "vežbe"}


def record(
    session: Session,
    entity: str,
    entity_id: int | None,
    action: str,
    details: dict | None = None,
    *,
    subject: str | None = None,
    semester: Semester | None = None,
) -> ChangeLog:
    """Dodaje zapis u sesiju. Upisuje se kad i izmena, na `commit`."""
    log = ChangeLog(
        user_id=session.info.get(USER_ID),
        entity=entity,
        entity_id=entity_id,
        action=action,
        subject=None if subject is None else subject[:SUBJECT_LENGTH],
        academic_year=None if semester is None else semester.academic_year,
        term=None if semester is None else semester.term,
        details=plain(details or {}),
    )
    session.add(log)
    return log


def plain(value):
    """Vrednost kakva staje u JSON, bez tajni."""
    if isinstance(value, dict):
        return {
            key: REMOVED if any(word in str(key).lower() for word in SECRET_WORDS) else plain(item)
            for key, item in value.items()
        }
    if isinstance(value, (list, tuple, set)):
        return [plain(item) for item in value]
    if isinstance(value, enum.Enum):
        return value.value
    if isinstance(value, (datetime.date, datetime.time)):
        return value.isoformat()
    return value


def difference(before: dict, after: dict) -> dict | None:
    """Samo polja koja su se promenila, kao `from` i `to`. Bez promene nema zapisa."""
    changed = [key for key in after if before.get(key) != after[key]]
    if not changed:
        return None
    return {"from": {key: before.get(key) for key in changed}, "to": {key: after[key] for key in changed}}


def teacher_name(teacher: Teacher) -> str:
    return f"{teacher.first_name} {teacher.last_name}"


def class_name(class_session: ClassSession) -> str:
    """Na primer "Kompajleri, predavanja, Petrović"."""
    allocation = class_session.allocation
    return f"{allocation.course.name}, {CLASS_TYPES[allocation.class_type]}, {class_session.teacher.last_name}"
