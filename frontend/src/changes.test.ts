import { describe, expect, it } from "vitest";

import type { ChangeStatus, OccurrenceChange } from "./api";
import { filterChanges, filterOptions, NO_FILTER, weekLink } from "./changes";
import { group, placement } from "./testing";

let nextId = 1;

function change(
  options: { teacher?: [number, string]; course?: [number, string]; groups?: string[]; status?: ChangeStatus } = {},
): OccurrenceChange {
  const [teacherId, lastName] = options.teacher ?? [1, "Petrović"];
  const [courseId, courseName] = options.course ?? [1, "Algebra"];
  const original = placement((options.groups ?? ["101"]).map((name) => group(name, "RN", 1)));
  original.teacher = { id: teacherId, first_name: "Ime", last_name: lastName };
  original.course = { ...original.course, id: courseId, name: courseName };
  original.date = "2026-10-15";
  return {
    id: nextId++,
    reason: null,
    original,
    makeup: null,
    no_makeup: options.status === "no_makeup",
    status: options.status ?? "pending",
  };
}

describe("filterChanges", () => {
  const algebra = change({ teacher: [1, "Petrović"], course: [1, "Algebra"], status: "pending" });
  const analysis = change({ teacher: [2, "Jovanović"], course: [2, "Analiza"], status: "made_up" });
  const dropped = change({ teacher: [1, "Petrović"], course: [2, "Analiza"], status: "no_makeup" });
  const all = [algebra, analysis, dropped];

  it("keeps everything without filters", () => {
    expect(filterChanges(all, NO_FILTER)).toEqual(all);
  });

  it("filters by teacher", () => {
    expect(filterChanges(all, { ...NO_FILTER, teacherId: 1 })).toEqual([algebra, dropped]);
  });

  it("filters by course", () => {
    expect(filterChanges(all, { ...NO_FILTER, courseId: 2 })).toEqual([analysis, dropped]);
  });

  it("filters by status", () => {
    expect(filterChanges(all, { ...NO_FILTER, status: "made_up" })).toEqual([analysis]);
  });

  it("filters by any of the groups of a class", () => {
    const shared = change({ groups: ["201", "202"] });
    const second = shared.original.student_groups[1].id;
    expect(filterChanges([...all, shared], { ...NO_FILTER, groupId: second })).toEqual([shared]);
  });

  it("combines filters", () => {
    expect(filterChanges(all, { ...NO_FILTER, teacherId: 1, courseId: 2 })).toEqual([dropped]);
    expect(filterChanges(all, { ...NO_FILTER, teacherId: 2, status: "pending" })).toEqual([]);
  });
});

describe("filterOptions", () => {
  it("lists each teacher, course and group once, sorted", () => {
    const changes = [
      change({ teacher: [2, "Petrović"], course: [2, "Analiza"], groups: ["102", "101"] }),
      change({ teacher: [1, "Jovanović"], course: [1, "Algebra"], groups: ["11"] }),
      change({ teacher: [2, "Petrović"], course: [2, "Analiza"], groups: ["9"] }),
    ];
    const options = filterOptions(changes);
    expect(options.teachers.map((option) => option.label)).toEqual(["Jovanović Ime", "Petrović Ime"]);
    expect(options.courses).toEqual([
      { id: 1, label: "Algebra" },
      { id: 2, label: "Analiza" },
    ]);
    expect(options.groups.map((option) => option.label)).toEqual(["9", "11", "101", "102"]);
  });
});

describe("weekLink", () => {
  it("opens the teacher's schedule in the week of the date", () => {
    expect(weekLink(7, "2026-10-15")).toBe("/raspored?po=nastavnik&id=7&nedelja=2026-10-12");
    expect(weekLink(7, "2026-10-12")).toBe("/raspored?po=nastavnik&id=7&nedelja=2026-10-12");
  });
});
