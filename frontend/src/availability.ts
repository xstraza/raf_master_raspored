/** Mreža dostupnosti nastavnika: stanja ćelija i bojenje. */
import type { Availability, AvailabilityInput, Cell, Evaluation } from "./api";

/** Stanje ćelije. Slobodne ćelije se ne čuvaju. */
export type CellState = "free" | "unavailable" | "avoid" | "prefer";
export const MARKED: Exclude<CellState, "free">[] = ["unavailable", "avoid", "prefer"];

/** Stanja označenih ćelija, po ključu "dan:slot". */
export type Marks = ReadonlyMap<string, CellState>;

export type GridSize = { days: number[]; slots_per_day: number };

export const key = (day: number, slot: number) => `${day}:${slot}`;

export function stateOf(marks: Marks, day: number, slot: number): CellState {
  return marks.get(key(day, slot)) ?? "free";
}

export function marksOf(availability: Pick<Availability, "unavailable" | "avoid" | "prefer">): Marks {
  const marks = new Map<string, CellState>();
  for (const state of MARKED) for (const [day, slot] of availability[state]) marks.set(key(day, slot), state);
  return marks;
}

/** Ćelije jednog stanja, po danu pa po slotu. */
export function cellsOf(marks: Marks, state: CellState): Cell[] {
  return [...marks]
    .filter(([, marked]) => marked === state)
    .map(([cell]) => cell.split(":").map(Number) as Cell)
    .sort((a, b) => a[0] - b[0] || a[1] - b[1]);
}

function set(marks: Marks, cells: Cell[], state: CellState): Marks {
  const next = new Map(marks);
  for (const [day, slot] of cells) {
    if (state === "free") next.delete(key(day, slot));
    else next.set(key(day, slot), state);
  }
  return next;
}

/** Boji pravougaonik između dve ćelije. Dani se računaju po redosledu u mreži, ne po broju. */
export function paintRect(marks: Marks, grid: GridSize, from: Cell, to: Cell, state: CellState): Marks {
  const [a, b] = [grid.days.indexOf(from[0]), grid.days.indexOf(to[0])];
  const days = grid.days.slice(Math.min(a, b), Math.max(a, b) + 1);
  const [first, last] = [Math.min(from[1], to[1]), Math.max(from[1], to[1])];
  const cells: Cell[] = [];
  for (const day of days) for (let slot = first; slot <= last; slot++) cells.push([day, slot]);
  return set(marks, cells, state);
}

export function paintDay(marks: Marks, grid: GridSize, day: number, state: CellState): Marks {
  return paintRect(marks, grid, [day, 0], [day, grid.slots_per_day - 1], state);
}

/** Boji isti slot u svim danima. */
export function paintSlot(marks: Marks, grid: GridSize, slot: number, state: CellState): Marks {
  return paintRect(marks, grid, [grid.days[0], slot], [grid.days[grid.days.length - 1], slot], state);
}

/**
 * Slobodne ćelije postaju „ne može”, a „ne može” slobodne, za odgovor „mogu samo tada”:
 * prvo se označi kad nastavnik može, pa se obrne. „Radije ne” i „želi” ostaju.
 */
export function invert(marks: Marks, grid: GridSize): Marks {
  const next = new Map(marks);
  for (const day of grid.days) {
    for (let slot = 0; slot < grid.slots_per_day; slot++) {
      const state = stateOf(marks, day, slot);
      if (state === "free") next.set(key(day, slot), "unavailable");
      if (state === "unavailable") next.delete(key(day, slot));
    }
  }
  return next;
}

export type EntryStatus = "none" | "unconfirmed" | "entered" | "no_restrictions";

export function statusOf(
  availability: Pick<Availability, "entered" | "no_restrictions" | "unconfirmed">,
): EntryStatus {
  if (!availability.entered) return "none";
  if (availability.unconfirmed) return "unconfirmed";
  return availability.no_restrictions ? "no_restrictions" : "entered";
}

/** Šta se šalje serveru. Oznaka „bez ograničenja” ne ide uz označene ćelije. */
export function inputOf(
  marks: Marks,
  rest: Pick<AvailabilityInput, "avoid_priority" | "prefer_priority" | "note" | "no_restrictions">,
): AvailabilityInput {
  return {
    unavailable: cellsOf(marks, "unavailable"),
    avoid: cellsOf(marks, "avoid"),
    prefer: cellsOf(marks, "prefer"),
    ...rest,
    no_restrictions: rest.no_restrictions && marks.size === 0,
  };
}

/** Koliko slotova časa pada u koje stanje. `prefer` su slotovi van željenih ćelija nastavnika koji ih ima. */
export type Landing = { unavailable: number; avoid: number; prefer: number };

/** Gde bi čas pao u mreži svog nastavnika, isto kako to računa evaluator na serveru. */
export function landing(marks: Marks | undefined, day: number, startSlot: number, durationSlots: number): Landing {
  const found = { unavailable: 0, avoid: 0, prefer: 0 };
  if (!marks) return found;
  const wishes = [...marks.values()].includes("prefer");
  for (let slot = startSlot; slot < startSlot + durationSlots; slot++) {
    const state = stateOf(marks, day, slot);
    if (state === "unavailable") found.unavailable++;
    if (state === "avoid") found.avoid++;
    if (state === "free" && wishes) found.prefer++;
  }
  return found;
}

const WINDOW_KINDS: readonly string[] = ["unavailable", "avoid", "prefer"];

/**
 * Kazna i broj tvrdih prekršaja koji potiču od vremenskih prozora, za sve nastavnike ili za jednog.
 * Ocena verzije broji i osnovna pravila, na primer preklapanja, a ona nisu dostupnost nastavnika.
 */
export function windowScore(
  evaluation: Evaluation,
  teacherId: number | null = null,
): { score: number; hard_violations: number } {
  const own = evaluation.violations.filter(
    (violation) => WINDOW_KINDS.includes(violation.kind) && (teacherId === null || violation.teacher_id === teacherId),
  );
  return {
    score: own.reduce((sum, violation) => sum + violation.penalty, 0),
    hard_violations: own.filter((violation) => violation.is_hard).length,
  };
}
