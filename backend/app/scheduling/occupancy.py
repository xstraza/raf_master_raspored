"""Tabele zauzeća: koliko časova nastavnik, grupa i učionica imaju u svakom slotu nedelje.

Čuva se broj, a ne samo da li je zauzeto, pa raspored sme da ima preklapanja dok se
popravlja. Čas se dodaje i skida u vremenu srazmernom svom trajanju.
"""

from app.scheduling.problem import ClassSpec, Problem, Spot

DAYS_IN_WEEK = 7


class Occupancy:
    def __init__(self, problem: Problem):
        self.problem = problem
        self._cells = DAYS_IN_WEEK * problem.slots_per_day
        self.teachers: dict[int, list[int]] = {}
        self.groups: dict[int, list[int]] = {}
        self.rooms: dict[int, list[int]] = {}

    def cells(self, cls: ClassSpec, spot: Spot) -> range:
        """Ćelije nedelje koje čas zauzima. Deo časa van mreže termina se ne računa."""
        slots_per_day = self.problem.slots_per_day
        if not 0 <= spot.day < DAYS_IN_WEEK:
            return range(0)
        first = max(spot.start_slot, 0)
        last = min(spot.start_slot + cls.duration, slots_per_day)
        return range(spot.day * slots_per_day + first, spot.day * slots_per_day + max(first, last))

    def _row(self, table: dict[int, list[int]], key: int) -> list[int]:
        row = table.get(key)
        if row is None:
            row = table[key] = [0] * self._cells
        return row

    def _rows(self, cls: ClassSpec, spot: Spot) -> list[list[int]]:
        rows = [self._row(self.teachers, cls.teacher_id)]
        rows.extend(self._row(self.groups, group_id) for group_id in cls.group_ids)
        if not self.problem.room_by_id[spot.room_id].is_online:
            rows.append(self._row(self.rooms, spot.room_id))
        return rows

    def add(self, cls: ClassSpec, spot: Spot) -> None:
        self._change(cls, spot, 1)

    def remove(self, cls: ClassSpec, spot: Spot) -> None:
        self._change(cls, spot, -1)

    def _change(self, cls: ClassSpec, spot: Spot, by: int) -> None:
        cells = self.cells(cls, spot)
        for row in self._rows(cls, spot):
            for cell in cells:
                row[cell] += by

    def clashes(self, cls: ClassSpec, spot: Spot) -> int:
        """U koliko slotova bi čas, koji još nije u tabelama, delio nastavnika, neku grupu ili učionicu.

        Svaki slot se broji posebno za nastavnika, za grupe i za učionicu, pa mesto bez konflikta daje nulu.
        """
        cells = self.cells(cls, spot)
        rows = self._rows(cls, spot)
        teacher_row, group_rows = rows[0], rows[1 : 1 + len(cls.group_ids)]
        room_rows = rows[1 + len(cls.group_ids) :]
        found = 0
        for cell in cells:
            found += teacher_row[cell] > 0
            found += any(row[cell] > 0 for row in group_rows)
            found += any(row[cell] > 0 for row in room_rows)
        return found

    def blockers(self, cls: ClassSpec, spot: Spot) -> tuple[bool, bool, bool]:
        """Šta času, koji još nije u tabelama, zauzima mesto: nastavnik, neka grupa, učionica."""
        cells = self.cells(cls, spot)
        rows = self._rows(cls, spot)
        groups = len(cls.group_ids)
        return (
            any(rows[0][cell] for cell in cells),
            any(row[cell] for row in rows[1 : 1 + groups] for cell in cells),
            any(row[cell] for row in rows[1 + groups :] for cell in cells),
        )

    def is_free(self, cls: ClassSpec, spot: Spot) -> bool:
        """Da li su nastavnik, sve grupe i učionica slobodni u svim slotovima časa."""
        cells = self.cells(cls, spot)
        return not any(row[cell] for row in self._rows(cls, spot) for cell in cells)

    def day_mask(self, row: list[int], day: int) -> int:
        """Zauzeti slotovi jednog dana kao bitovi: bit 0 je prvi slot."""
        start = day * self.problem.slots_per_day
        mask = 0
        for slot in range(self.problem.slots_per_day):
            if row[start + slot]:
                mask |= 1 << slot
        return mask

    def overlaps(self, cls: ClassSpec, spot: Spot) -> tuple[int, int, int]:
        """U koliko svojih slotova čas, koji je već u tabelama, deli nastavnika, neku grupu i učionicu."""
        cells = self.cells(cls, spot)
        teacher_row = self._row(self.teachers, cls.teacher_id)
        group_rows = [self._row(self.groups, group_id) for group_id in cls.group_ids]
        room = self.problem.room_by_id[spot.room_id]
        room_row = None if room.is_online else self._row(self.rooms, spot.room_id)
        teacher = sum(1 for cell in cells if teacher_row[cell] > 1)
        group = sum(1 for cell in cells if any(row[cell] > 1 for row in group_rows))
        in_room = 0 if room_row is None else sum(1 for cell in cells if room_row[cell] > 1)
        return teacher, group, in_room
