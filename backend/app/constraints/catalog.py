"""Šta je tip ograničenja. Tip je definisan u kodu, a njegovi primerci su redovi tabele `constraints`.

Funkcija kazne je čista funkcija nad delom rasporeda od kog pravilo zavisi. Evaluator je
sabira preko svih delova, a generator ponovo računa samo delove koje pomeranje dotiče.
"""

from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, field

from sqlalchemy.orm import Session

from app.models import Semester
from app.scheduling.problem import ClassSpec, ConstraintSpec, Spot


class InvalidConstraint(ValueError):
    """Primerak ograničenja koji tip ne prihvata. Poruka je za korisnika."""


@dataclass(frozen=True)
class Finding:
    """Ishod jednog pravila nad jednim delom rasporeda. Tvrd prekršaj nema kaznu."""

    # Šta je prekršeno, u rečniku pravila. Kod vremenskog prozora vrsta prozora.
    kind: str
    is_hard: bool
    # Koliko slotova časa krši pravilo.
    slots: int
    penalty: int = 0
    # Primerak iz kataloga. Osnovna pravila ga nemaju.
    constraint_id: int | None = None
    priority: int | None = None


@dataclass(frozen=True)
class Violation:
    """Čas koji krši jedno pravilo. Tvrd prekršaj nema kaznu: raspored sa njim nije ispravan."""

    constraint_id: int | None
    placement_id: int | None
    class_session_id: int
    teacher_id: int
    kind: str
    is_hard: bool
    priority: int | None
    slots: int
    penalty: int
    # Razlog, za korisnika.
    reason: str


def penalty_per_slot(priority: int) -> int:
    """Kazna za jedan slot mekog prekršaja. Za sada linearna: prioritet 3 košta 3."""
    return priority


# Pravilo nad jednim smeštajem: šta čas krši na datom mestu.
PlacementRule = Callable[[ClassSpec, Spot], Iterable[Finding]]


@dataclass(frozen=True)
class ConstraintType:
    name: str
    label: str
    # Proverava parametre, težinu i oznaku tvrdo ili meko za dati semestar. Vraća parametre
    # u obliku u kom se čuvaju, ili diže InvalidConstraint.
    check: Callable[[Session, Semester, dict, int, bool], dict]
    # Od primeraka ovog tipa pravi funkciju kazne nad jednim smeštajem.
    placement_rule: Callable[[Sequence[ConstraintSpec]], PlacementRule]
    # Razlog za korisnika, po vrsti prekršaja.
    reasons: Mapping[str, str] = field(default_factory=dict)
