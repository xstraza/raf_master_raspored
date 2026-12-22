import type { Event, Placement, Room } from "./api";
import { compareProgram, owners } from "./colors";

/** Filter zbirnog prikaza. Prazan spisak znači bez ograničenja. */
export type Filter = { programs: string[]; years: number[] };

export const NO_FILTER: Filter = { programs: [], years: [] };

export function isFiltered(filter: Filter): boolean {
  return filter.programs.length > 0 || filter.years.length > 0;
}

/** Čas odgovara filteru ako mu bar jedan vlasnik odgovara i po programu i po godini. */
export function matches(placement: Placement, filter: Filter): boolean {
  if (!isFiltered(filter)) return true;
  return owners(placement).some(
    ({ program, year }) =>
      (filter.programs.length === 0 || filter.programs.includes(program)) &&
      (filter.years.length === 0 || (year !== null && filter.years.includes(year))),
  );
}

/** Filter iz adrese: ?program=RN,SI&godina=2 */
export function readFilter(params: URLSearchParams): Filter {
  const list = (name: string) => (params.get(name) ?? "").split(",").filter(Boolean);
  return {
    programs: list("program"),
    years: list("godina")
      .map(Number)
      .filter((year) => Number.isInteger(year) && year > 0),
  };
}

export function writeFilter(params: URLSearchParams, filter: Filter): URLSearchParams {
  const next = new URLSearchParams(params);
  const set = (name: string, values: (string | number)[]) =>
    values.length > 0 ? next.set(name, values.join(",")) : next.delete(name);
  set("program", filter.programs);
  set("godina", [...filter.years].sort());
  return next;
}

/** Učionice koje se broje u kapacitet zgrade. Onlajn učionica nije u zgradi. */
export function buildingRooms(rooms: Room[]): Room[] {
  return rooms.filter((room) => room.room_type !== "online");
}

/** Da li čas traje u datom satu datog dana. */
export function runsAt(placement: Placement, day: number, slot: number): boolean {
  return placement.day === day && placement.start_slot <= slot && slot < placement.start_slot + placement.duration_slots;
}

/** Da li događaj traje u datom satu datog dana. */
export function eventRunsAt(event: Event, day: number, slot: number): boolean {
  return event.day === day && event.start_slot <= slot && slot < event.start_slot + event.duration_slots;
}

/** Jedan sat jednog dana u nedeljnom pregledu. */
export type Cell = {
  day: number;
  slot: number;
  /** Zauzete učionice zgrade, po svim časovima i događajima, bez obzira na filter. */
  occupied: number;
  /** Učionice zgrade. */
  total: number;
  /** Časovi koji odgovaraju filteru i tada traju. */
  shown: Placement[];
};

export function weekCells(
  placements: Placement[],
  days: number[],
  slotsPerDay: number,
  rooms: Room[],
  filter: Filter,
  events: Event[] = [],
): Cell[][] {
  const building = new Set(buildingRooms(rooms).map((room) => room.id));
  return days.map((day) =>
    Array.from({ length: slotsPerDay }, (_, slot) => {
      const running = placements.filter((placement) => runsAt(placement, day, slot));
      const taken = [
        ...running.map((placement) => placement.room.id),
        ...events.filter((event) => eventRunsAt(event, day, slot)).map((event) => event.room.id),
      ];
      const occupied = new Set(taken.filter((id) => building.has(id)));
      return {
        day,
        slot,
        occupied: occupied.size,
        total: building.size,
        shown: running.filter((placement) => matches(placement, filter)),
      };
    }),
  );
}

/** Koliko je zgrada puna: bez slobodne učionice, ili sa najviše dve. */
export function pressure(cell: Cell): "full" | "almost" | null {
  const free = cell.total - cell.occupied;
  if (cell.total === 0) return null;
  if (free <= 0) return "full";
  return free <= 2 ? "almost" : null;
}

/** Koliko je ćelija ispunjena, od 0 do 1: udeo zauzetih učionica, a uz filter udeo u najpunijoj ćeliji. */
export function intensity(cell: Cell, cells: Cell[][], filter: Filter): number {
  if (!isFiltered(filter)) return cell.total === 0 ? 0 : cell.occupied / cell.total;
  const most = Math.max(0, ...cells.flat().map((other) => other.shown.length));
  return most === 0 ? 0 : cell.shown.length / most;
}

/** Deo trake boja: koliko časova u ćeliji pripada jednom programu, ili više njih. */
export type Segment = { program: string; count: number } | { program: null; count: number };

/**
 * Programi časova u ćeliji, po utvrđenom redu. Godina se ne razlikuje, jer bi
 * traka postala niz tankih pruga. Čas više programa ili bez programa je na kraju.
 */
export function segments(shown: Placement[]): Segment[] {
  const counts = new Map<string | null, number>();
  for (const placement of shown) {
    const programs = new Set(owners(placement).map((owner) => owner.program));
    const program = programs.size === 1 ? [...programs][0] : null;
    counts.set(program, (counts.get(program) ?? 0) + 1);
  }
  return [...counts]
    .map(([program, count]) => ({ program, count }) as Segment)
    .sort((a, b) =>
      a.program === null ? 1 : b.program === null ? -1 : compareProgram(a.program, b.program),
    );
}

/** Broj časova po danu i po satu, uz filter. Čas se u satu broji dok traje, a u danu jednom. */
export function totals(cells: Cell[][]): { byDay: number[]; bySlot: number[] } {
  const byDay = cells.map((row) => new Set(row.flatMap((cell) => cell.shown.map((placement) => placement.id))).size);
  const bySlot = (cells[0] ?? []).map((_, slot) => cells.reduce((sum, row) => sum + row[slot].shown.length, 0));
  return { byDay, bySlot };
}
