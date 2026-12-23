"""Šta je tip ograničenja. Tip je definisan u kodu, a njegovi primerci su redovi tabele `constraints`."""

from collections.abc import Callable
from dataclasses import dataclass

from sqlalchemy.orm import Session

from app.models import Semester


class InvalidConstraint(ValueError):
    """Primerak ograničenja koji tip ne prihvata. Poruka je za korisnika."""


@dataclass(frozen=True)
class ConstraintType:
    name: str
    label: str
    # Proverava parametre, težinu i oznaku tvrdo ili meko za dati semestar. Vraća parametre
    # u obliku u kom se čuvaju, ili diže InvalidConstraint.
    check: Callable[[Session, Semester, dict, int, bool], dict]
