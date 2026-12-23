"""Šta je tip ograničenja. Tip je definisan u kodu, a njegovi primerci su redovi tabele `constraints`."""

from collections.abc import Callable
from dataclasses import dataclass

from sqlalchemy.orm import Session

from app.models import Constraint, Placement, Semester


class InvalidConstraint(ValueError):
    """Primerak ograničenja koji tip ne prihvata. Poruka je za korisnika."""


@dataclass(frozen=True)
class Violation:
    """Čas koji krši jedno ograničenje. Tvrd prekršaj nema kaznu: raspored sa njim nije ispravan."""

    constraint_id: int
    placement_id: int
    class_session_id: int
    teacher_id: int
    # Šta je prekršeno, u rečniku tipa. Kod vremenskog prozora vrsta prozora.
    kind: str
    is_hard: bool
    priority: int | None
    # Koliko slotova časa krši ograničenje.
    slots: int
    penalty: int


def penalty_per_slot(priority: int) -> int:
    """Kazna za jedan slot mekog prekršaja. Za sada linearna: prioritet 3 košta 3."""
    return priority


@dataclass(frozen=True)
class ConstraintType:
    name: str
    label: str
    # Proverava parametre, težinu i oznaku tvrdo ili meko za dati semestar. Vraća parametre
    # u obliku u kom se čuvaju, ili diže InvalidConstraint.
    check: Callable[[Session, Semester, dict, int, bool], dict]
    # Funkcija kazne: prekršaji svih primeraka ovog tipa u datim smeštajima.
    evaluate: Callable[[list[Constraint], list[Placement]], list[Violation]]
