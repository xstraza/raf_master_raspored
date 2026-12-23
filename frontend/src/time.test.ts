import { describe, expect, test } from "vitest";

import { clock, slotLabel, slotMinute } from "./time";

const grid = { first_slot_start: "09:15:00", slot_minutes: 60 };

describe("vreme slota", () => {
  test("slot počinje kad kaže mreža termina", () => {
    expect(clock(slotMinute(grid, 0))).toBe("09:15");
    expect(clock(slotMinute(grid, 3))).toBe("12:15");
  });

  test("oznaka na osi je pun sat", () => {
    expect(slotLabel(grid, 0)).toBe("09:00");
    expect(slotLabel(grid, 11)).toBe("20:00");
  });

  test("oznake kraćih slotova ostaju različite", () => {
    const halves = { first_slot_start: "09:15:00", slot_minutes: 30 };

    expect([0, 1, 2].map((slot) => slotLabel(halves, slot))).toEqual(["09:00", "09:30", "10:00"]);
  });

  test("mreža koja počinje na pun sat ima iste oznake kao vremena", () => {
    expect(slotLabel({ first_slot_start: "08:00:00", slot_minutes: 60 }, 2)).toBe("10:00");
  });
});
