"""Generatori rasporeda. Svaki je iza istog ugovora (odeljak 8 specifikacije), pa se mogu zameniti i porediti."""

from app.generator import fake, local
from app.generator.contract import Solution, SolveSettings, Solver, Status, Unplaced

FAKE = "fake"
LOCAL = "local"

GENERATORS: dict[str, Solver] = {FAKE: fake.solve, LOCAL: local.solve}

__all__ = ["FAKE", "LOCAL", "GENERATORS", "Solution", "SolveSettings", "Solver", "Status", "Unplaced"]
