"""Provera izvodljivosti dostupnosti jednog nastavnika: da li mu mreža ostavlja mesta za njegove časove.

Gleda samo mrežu i opterećenje tog nastavnika. Sukobe preko više nastavnika, grupa i učionica
može da nađe samo generator.
"""

from dataclasses import dataclass

from app.constraints.time_window import Cell

ERROR, WARNING = "error", "warning"
# Ispod ovog odnosa slobodnih slotova i slotova nastave ostaje malo mesta kad se uračunaju grupe i učionice.
TIGHT_FACTOR = 1.5


@dataclass(frozen=True)
class Finding:
    level: str
    message: str


def longest_free_run(days: list[int], slots_per_day: int, unavailable: set[Cell]) -> int:
    """Najduži neprekinut niz slotova u jednom danu u kojima nastavnik može."""
    longest = 0
    for day in days:
        run = 0
        for slot in range(slots_per_day):
            run = 0 if (day, slot) in unavailable else run + 1
            longest = max(longest, run)
    return longest


def findings(
    days: list[int], slots_per_day: int, unavailable: set[Cell], prefer: set[Cell], durations: list[int]
) -> list[Finding]:
    """Nalazi za nastavnika čiji časovi traju `durations` slotova. Greške su pre upozorenja."""
    load = sum(durations)
    if load == 0:
        return []
    available = len(days) * slots_per_day - len(unavailable)
    found = []

    if available < load:
        found.append(Finding(ERROR, f"Nema dovoljno mesta: nastave je {load} č, a slobodnih termina {available}."))
    longest_class, longest_run = max(durations), longest_free_run(days, slots_per_day, unavailable)
    if longest_class > longest_run:
        found.append(
            Finding(
                ERROR,
                f"Čas ne može da stane: najduži čas traje {longest_class} č, "
                f"a najduži slobodan niz u danu {longest_run} č.",
            )
        )
    if load <= available < TIGHT_FACTOR * load:
        found.append(Finding(WARNING, f"Tesno: nastave je {load} č, a slobodnih termina samo {available}."))
    if prefer and len(prefer) < load:
        found.append(
            Finding(WARNING, f"Premalo željenih termina: nastave je {load} č, a željenih termina {len(prefer)}.")
        )
    return found
