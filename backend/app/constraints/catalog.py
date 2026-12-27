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
    """Prekršeno pravilo i deo rasporeda na kom je prekršeno.

    Pravilo nad smeštajem navodi čas i njegovog nastavnika. Pravilo nad danom navodi nastavnika
    ili grupu i dan, a pravilo nad parom grupu i predmet. Tvrd prekršaj nema kaznu: raspored
    sa njim nije ispravan.
    """

    constraint_id: int | None
    kind: str
    is_hard: bool
    priority: int | None
    # Koliko jedinica krši pravilo: slotova časa, slotova pauze, slotova preko granice ili jedan dan.
    slots: int
    penalty: int
    # Razlog, za korisnika.
    reason: str
    placement_id: int | None = None
    class_session_id: int | None = None
    teacher_id: int | None = None
    group_id: int | None = None
    day: int | None = None
    course_id: int | None = None


def penalty_per_slot(priority: int) -> int:
    """Kazna za jedan slot mekog prekršaja. Za sada linearna: prioritet 3 košta 3."""
    return priority


# Pravilo nad jednim smeštajem: šta čas krši na datom mestu.
PlacementRule = Callable[[ClassSpec, Spot], Iterable[Finding]]
# Pravilo nad jednim danom nastavnika ili grupe. Prima vrstu subjekta i zauzete slotove dana
# kao bitove: bit 0 je prvi slot. Zavisi samo od toga, pa se ishod može pamtiti.
DayRule = Callable[[str, int], Iterable[Finding]]
# Pravilo nad jednim parom grupe i predmeta. Prima početke predavanja i početke vežbi u nedelji,
# kao redni broj slota od ponedeljka.
PairRule = Callable[[Sequence[int], Sequence[int]], Iterable[Finding]]

TEACHER = "teacher"
GROUP = "group"


@dataclass(frozen=True)
class ConstraintType:
    name: str
    label: str
    # Proverava parametre, težinu i oznaku tvrdo ili meko za dati semestar. Vraća parametre
    # u obliku u kom se čuvaju, ili diže InvalidConstraint.
    check: Callable[[Session, Semester, dict, int, bool], dict]
    # Razlog za korisnika, po vrsti prekršaja.
    reasons: Mapping[str, str] = field(default_factory=dict)
    # Od primeraka ovog tipa pravi funkciju kazne nad delom rasporeda. Tip zadaje onu koja mu treba.
    placement_rule: Callable[[Sequence[ConstraintSpec]], PlacementRule] | None = None
    day_rule: Callable[[Sequence[ConstraintSpec]], DayRule] | None = None
    pair_rule: Callable[[Sequence[ConstraintSpec]], PairRule] | None = None
    # Pravilo za ceo raspored ima najviše jedan primerak u semestru. Dok ga korisnik ne unese,
    # važi sa ovom težinom i ovim parametrima.
    default_weight: int | None = None
    default_parameters: Mapping = field(default_factory=dict)

    @property
    def is_general(self) -> bool:
        return self.default_weight is not None
