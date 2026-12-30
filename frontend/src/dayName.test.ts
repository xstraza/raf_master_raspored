import { describe, expect, it } from "vitest";

import type { Schedule } from "./api";
import { closedLabel, dayName, isClosed } from "./dayName";

const typical: Schedule = {
  days: [0, 1, 2, 3, 4],
  first_slot_start: "09:15:00",
  slots_per_day: 12,
  slot_minutes: 60,
  version: { id: 1, name: "Raspored", status: "final" },
  week: null,
  placements: [],
  events: [],
  unplaced: [],
  pending: [],
  permanent: [],
};

const firstWeek: Schedule = {
  ...typical,
  week: {
    start: "2026-10-05",
    days: [0, 1, 2, 3, 4].map((day) => ({
      day,
      date: `2026-10-0${5 + day}`,
      in_semester: day >= 2,
      non_teaching: day === 4 ? "Dan fakulteta" : null,
    })),
  },
};

describe("dayName", () => {
  it("is only the name of the day in the typical week", () => {
    expect(dayName(typical, 2)).toBe("Sreda");
  });

  it("carries the date in a chosen week", () => {
    expect(dayName(firstWeek, 0)).toBe("Ponedeljak 5. 10.");
    expect(dayName(firstWeek, 4)).toBe("Petak 9. 10.");
  });
});

describe("isClosed", () => {
  it("no day is closed in the typical week", () => {
    expect(isClosed(typical, 0)).toBe(false);
  });

  it("a day before the first teaching day and a day in a non-teaching period are closed", () => {
    expect([0, 1, 2, 3, 4].map((day) => isClosed(firstWeek, day))).toEqual([true, true, false, false, true]);
  });
});

describe("closedLabel", () => {
  it("says why there are no classes", () => {
    expect(closedLabel(firstWeek, 0)).toBe("Van semestra");
    expect(closedLabel(firstWeek, 4)).toBe("Dan fakulteta");
  });

  it("is empty for a teaching day and in the typical week", () => {
    expect(closedLabel(firstWeek, 2)).toBeNull();
    expect(closedLabel(typical, 0)).toBeNull();
  });
});
