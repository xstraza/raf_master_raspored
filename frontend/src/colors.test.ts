import { describe, expect, it } from "vitest";

import { colorKey, hue, programsIn } from "./colors";
import { group, placement } from "./testing";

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
    expect(colorKey(placement([group("BP - ponovci", null, null)], { coursePrograms: ["RN"], studySemester: 4 }))).toEqual({
      kind: "program",
      program: "RN",
      year: 2,
    });
  });

  it("marks repeaters of a course shared by programs as mixed", () => {
    expect(colorKey(placement([group("OP - ponovci", null, null)], { coursePrograms: ["RN", "RI"] }))).toEqual({ kind: "mixed" });
  });

  it("leaves a class without any known program unknown", () => {
    expect(colorKey(placement([group("MCF", null, null)], { coursePrograms: [] }))).toEqual({ kind: "unknown" });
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
  it("lists every program that owns a class, in a fixed order", () => {
    const placements = [
      placement([group("111", "SI", 1)]),
      placement([group("101", "RN", 1)]),
      placement([group("101", "RN", 1), group("1d1", "MD", 1)]),
      placement([group("x1", "XY", 1)]),
    ];
    expect(programsIn(placements)).toEqual(["RN", "SI", "MD", "XY"]);
  });
});
