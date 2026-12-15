import type { CSSProperties } from "react";

import type { Placement } from "./api";

/**
 * Boja časa kaže čiji je: nijansa je studijski program, a svetlina godina.
 * Čas više programa ili godina je prugast, a čas bez poznatog programa siv.
 */
export type ColorKey =
  | { kind: "program"; program: string; year: number | null }
  | { kind: "mixed" }
  | { kind: "unknown" };

/** Programi bez godine: master ima jednu nijansu. */
const WITHOUT_YEAR = new Set(["MS"]);

const HUES: Record<string, number> = { RN: 214, SI: 135, RI: 28, S: 272, MD: 330, MS: 178 };

export const YEARS = [1, 2, 3, 4] as const;

function key(program: string, year: number | null): ColorKey {
  return { kind: "program", program, year: WITHOUT_YEAR.has(program) ? null : year };
}

/**
 * Određuje se po grupama koje imaju program. Ponovci se ne računaju, osim kad
 * na času nema drugih: tada odlučuju program i semestar predmeta.
 */
export function colorKey(placement: Placement): ColorKey {
  const found = new Map<string, ColorKey>();
  for (const group of placement.student_groups) {
    if (!group.study_program) continue;
    const candidate = key(group.study_program.code, group.study_year);
    found.set(JSON.stringify(candidate), candidate);
  }
  if (found.size === 1) return [...found.values()][0];
  if (found.size > 1) return { kind: "mixed" };

  const programs = placement.course.study_programs;
  if (programs.length === 1) return key(programs[0].code, Math.ceil(placement.course.study_semester / 2));
  return programs.length > 1 ? { kind: "mixed" } : { kind: "unknown" };
}

/** Nijansa programa. Program koji nije u spisku dobija stalnu nijansu po nazivu. */
export function hue(program: string): number {
  if (program in HUES) return HUES[program];
  let hash = 0;
  for (const char of program) hash = (hash * 31 + char.charCodeAt(0)) % 360;
  return hash;
}

/** Svetlina pozadine po godini: prva najsvetlija. Tekst je taman na svakoj. */
function lightness(year: number | null): number {
  return year === null ? 80 : ([91, 84, 76, 68][Math.min(Math.max(year, 1), 4) - 1] ?? 80);
}

/** Pozadina i ivica časa, kao CSS promenljive koje koristi .block. */
export function colorStyle(colorKey: ColorKey): { className: string; style: CSSProperties } {
  if (colorKey.kind !== "program") return { className: colorKey.kind, style: {} };
  const h = hue(colorKey.program);
  return {
    className: "",
    style: {
      "--block": `hsl(${h} 60% ${lightness(colorKey.year)}%)`,
      "--block-edge": `hsl(${h} 55% 32%)`,
    } as CSSProperties,
  };
}

/** Programi koji se javljaju u rasporedu, za legendu, poznati prvo. */
export function programsIn(placements: Placement[]): string[] {
  const found = new Set<string>();
  for (const placement of placements) {
    const placementKey = colorKey(placement);
    if (placementKey.kind === "program") found.add(placementKey.program);
  }
  const order = Object.keys(HUES);
  return [...found].sort(
    (a, b) => (order.indexOf(a) + 1 || 99) - (order.indexOf(b) + 1 || 99) || a.localeCompare(b),
  );
}

export function hasYears(program: string): boolean {
  return !WITHOUT_YEAR.has(program);
}
