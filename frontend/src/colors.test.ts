import { describe, expect, it } from "vitest";

import type { Placement, PlacementGroup } from "./api";
import { colorKey, hue, programsIn } from "./colors";

let nextId = 1;

function group(name: string, program: string | null, year: number | null): PlacementGroup {
  return {
    id: nextId++,
    name,
    study_program: program === null ? null : { id: nextId++, code: program, name: null },
    study_year: year,
  };
}

function placement(groups: PlacementGroup[], coursePrograms: string[] = ["RN"], studySemester = 1): Placement {
  return {
    id: nextId++,
    day: 0,
    start_slot: 0,
    duration_slots: 2,
    class_type: "lecture",
    course: {
      id: 1,
      name: "Predmet",
      study_semester: studySemester,
      study_programs: coursePrograms.map((code) => ({ id: nextId++, code, name: null })),
    },
    teacher: { id: 1, first_name: "Ime", last_name: "Prezime" },
    room: { id: 1, name: "Raf 1" },
    student_groups: groups,
  };
}

describe("colorKey", () => {
  it("takes program and year from the groups", () => {
    expect(colorKey(placement([group("211", "SI", 2), group("212", "SI", 2)]))).toEqual({
      kind: "program",
      program: "SI",
      year: 2,
    });
  });

  it("marks a class of several programs as mixed", () => {
    expect(colorKey(placement([group("101", "RN", 1), group("111", "SI", 1)]))).toEqual({ kind: "mixed" });
  });

  it("marks a class of several years as mixed", () => {
    expect(colorKey(placement([group("201", "RN", 2), group("301", "RN", 3)]))).toEqual({ kind: "mixed" });
  });

  it("ignores repeaters next to regular groups", () => {
    expect(colorKey(placement([group("101", "RN", 1), group("OP - ponovci", null, null)]))).toEqual({
      kind: "program",
      program: "RN",
      year: 1,
    });
  });

  it("colors a class of only repeaters by its course", () => {
    expect(colorKey(placement([group("BP - ponovci", null, null)], ["RN"], 4))).toEqual({
      kind: "program",
      program: "RN",
      year: 2,
    });
  });

  it("marks repeaters of a course shared by programs as mixed", () => {
    expect(colorKey(placement([group("OP - ponovci", null, null)], ["RN", "RI"]))).toEqual({ kind: "mixed" });
  });

  it("leaves a class without any known program unknown", () => {
    expect(colorKey(placement([group("MCF", null, null)], []))).toEqual({ kind: "unknown" });
  });

  it("gives master one shade whatever the year", () => {
    expect(colorKey(placement([group("1sm1", "MS", 1), group("2sm1", "MS", 2)]))).toEqual({
      kind: "program",
      program: "MS",
      year: null,
    });
  });
});

describe("hue", () => {
  it("keeps the same hue for an unknown program", () => {
    expect(hue("XY")).toBe(hue("XY"));
    expect(hue("XY")).toBeGreaterThanOrEqual(0);
    expect(hue("XY")).toBeLessThan(360);
  });
});

describe("programsIn", () => {
  it("lists known programs in a fixed order, without mixed classes", () => {
    const placements = [
      placement([group("111", "SI", 1)]),
      placement([group("101", "RN", 1)]),
      placement([group("101", "RN", 1), group("1d1", "MD", 1)]),
    ];
    expect(programsIn(placements)).toEqual(["RN", "SI"]);
  });
});
