"""Osnovna pravila: uvek tvrda, nisu u katalogu i korisnik ih ne menja.

Nastavnik, grupa i učionica imaju najviše jedan čas u slotu, učionica prima grupe časa
i traženog je tipa sa traženom opremom. Čas u učionici tipa „online” ne zauzima učionicu
i ne proverava mu se kapacitet.
"""

from app.constraints.catalog import Finding
from app.scheduling.occupancy import Occupancy
from app.scheduling.problem import ClassSpec, Problem, RoomSpec, Spot

TEACHER_OVERLAP = "teacher_overlap"
GROUP_OVERLAP = "group_overlap"
ROOM_OVERLAP = "room_overlap"
CAPACITY = "capacity"
ROOM_TYPE = "room_type"
EQUIPMENT = "equipment"
OUTSIDE_GRID = "outside_grid"

REASONS = {
    TEACHER_OVERLAP: "Nastavnik ima drugi čas u istom terminu.",
    GROUP_OVERLAP: "Grupa ima drugi čas u istom terminu.",
    ROOM_OVERLAP: "U učionici je drugi čas u istom terminu.",
    CAPACITY: "Učionica je premala za grupe časa.",
    ROOM_TYPE: "Učionica nije traženog tipa.",
    EQUIPMENT: "Učionica nema traženu opremu.",
    OUTSIDE_GRID: "Čas je van mreže termina.",
}


def room_findings(cls: ClassSpec, room: RoomSpec) -> list[Finding]:
    """Da li učionica odgovara času. Ne zavisi od ostatka rasporeda."""
    found = []
    # Kapacitet se proverava samo kad su poznati i kapacitet učionice i veličine svih grupa.
    if not room.is_online and room.capacity is not None and cls.size is not None and cls.size > room.capacity:
        found.append(Finding(CAPACITY, True, cls.duration))
    if cls.required_room_type is not None and room.room_type != cls.required_room_type:
        found.append(Finding(ROOM_TYPE, True, cls.duration))
    if not cls.required_equipment <= room.equipment:
        found.append(Finding(EQUIPMENT, True, cls.duration))
    return found


def findings(problem: Problem, occupancy: Occupancy, cls: ClassSpec, spot: Spot) -> list[Finding]:
    """Osnovna pravila koja čas krši na svom mestu. Čas je već u tabelama zauzeća."""
    found = []
    if not problem.fits_grid(cls, spot):
        inside = len(occupancy.cells(cls, spot)) if spot.day in problem.days else 0
        found.append(Finding(OUTSIDE_GRID, True, cls.duration - inside))
    teacher, group, room = occupancy.overlaps(cls, spot)
    for kind, slots in ((TEACHER_OVERLAP, teacher), (GROUP_OVERLAP, group), (ROOM_OVERLAP, room)):
        if slots:
            found.append(Finding(kind, True, slots))
    found.extend(room_findings(cls, problem.room_by_id[spot.room_id]))
    return found
