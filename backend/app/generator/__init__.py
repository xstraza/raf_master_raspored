"""Generatori rasporeda. Svaki je iza istog ugovora (odeljak 8 specifikacije), pa se mogu zameniti i porediti."""

from app.generator import fake
from app.generator.contract import Solution, SolveSettings, Solver, Status, Unplaced

FAKE = "fake"

GENERATORS: dict[str, Solver] = {FAKE: fake.solve}

__all__ = ["FAKE", "GENERATORS", "Solution", "SolveSettings", "Solver", "Status", "Unplaced"]
