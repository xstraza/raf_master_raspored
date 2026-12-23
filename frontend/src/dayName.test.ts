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
  it("u tipskoj nedelji je samo naziv dana", () => {
    expect(dayName(typical, 2)).toBe("Sreda");
  });

  it("u izabranoj nedelji nosi datum", () => {
    expect(dayName(firstWeek, 0)).toBe("Ponedeljak 5. 10.");
    expect(dayName(firstWeek, 4)).toBe("Petak 9. 10.");
  });
});

describe("isClosed", () => {
  it("u tipskoj nedelji nijedan dan nije zatvoren", () => {
    expect(isClosed(typical, 0)).toBe(false);
  });

  it("zatvoren je dan pre prvog dana nastave i dan u neradnom periodu", () => {
    expect([0, 1, 2, 3, 4].map((day) => isClosed(firstWeek, day))).toEqual([true, true, false, false, true]);
  });
});

describe("closedLabel", () => {
  it("kaže zašto nema nastave", () => {
    expect(closedLabel(firstWeek, 0)).toBe("Van semestra");
    expect(closedLabel(firstWeek, 4)).toBe("Dan fakulteta");
  });

  it("prazan je za dan sa nastavom i u tipskoj nedelji", () => {
    expect(closedLabel(firstWeek, 2)).toBeNull();
    expect(closedLabel(typical, 0)).toBeNull();
  });
});
