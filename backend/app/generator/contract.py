"""Ugovor generatora: `solve(problem, settings, should_stop) -> Solution`.

Generator prima i vraća obične podatke i nema pristup bazi ni veb sloju. Ulaz je `Problem`
iz app.scheduling: mreža termina, učionice, časovi, primerci ograničenja, zaključani smeštaji
i, u režimu „doradi”, polazni smeštaji ostalih časova. Ishod nema prekršenih tvrdih ograničenja.
Ocenu ne računa generator, nego evaluator, da bi se različiti generatori poredili istom merom.
"""

import enum
from collections.abc import Callable
from dataclasses import dataclass, field

from app.scheduling.problem import Problem, Spot


class Mode(enum.StrEnum):
    SCRATCH = "scratch"  # ispočetka: zaključani smeštaji ostaju, ostali časovi se raspoređuju iznova
    IMPROVE = "improve"  # doradi: kreće se od polaznih smeštaja


class Status(enum.StrEnum):
    COMPLETE = "complete"  # potpun: svi časovi su raspoređeni
    PARTIAL = "partial"  # delimičan: neki časovi nisu stali
    UNSOLVABLE = "unsolvable"  # nerešiv: neki čas nema nijedno moguće mesto, ili su zaključani smeštaji u konfliktu


@dataclass(frozen=True)
class SolveSettings:
    time_limit_seconds: float = 60.0
    # Isti ulaz i isto seme daju isti ishod kad je pretraga ograničena brojem koraka, a ne vremenom.
    seed: int = 0
    mode: Mode = Mode.SCRATCH
    # Najveći broj koraka pretrage. Bez njega pretragu zaustavlja samo vreme.
    max_steps: int | None = None
    # Parametri koje razume samo određeni generator.
    options: dict = field(default_factory=dict)


@dataclass(frozen=True)
class Unplaced:
    """Čas koji nije raspoređen i šta ga je sprečilo, za korisnika."""

    class_id: int
    reason: str


@dataclass(frozen=True)
class Solution:
    # Mesto svakog raspoređenog časa, uključujući zaključane.
    placements: dict[int, Spot]
    unplaced: list[Unplaced]
    status: Status


# Funkcija koju generator povremeno poziva. Kad vrati tačno, generator staje i vraća šta ima.
ShouldStop = Callable[[], bool]
Solver = Callable[[Problem, SolveSettings, ShouldStop], Solution]


def never_stop() -> bool:
    return False
