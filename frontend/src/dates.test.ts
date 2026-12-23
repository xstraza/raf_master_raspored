import { describe, expect, it } from "vitest";

import {
  addDays,
  formatDate,
  formatDay,
  formatWeek,
  isDate,
  mondayOf,
  teachingWeekOf,
  teachingWeeks,
  today,
  weekdayOf,
  weekNumber,
} from "./dates";

// Nastava počinje u sredu 7. 10. 2026. i završava se u utorak 12. 1. 2027.
const START = "2026-10-07";
const END = "2027-01-12";

describe("isDate", () => {
  it("accepts only a date that exists", () => {
    expect(isDate("2026-10-05")).toBe(true);
    expect(isDate("2026-02-30")).toBe(false);
    expect(isDate("2026-13-01")).toBe(false);
    expect(isDate("tipska")).toBe(false);
    expect(isDate("5. 10. 2026.")).toBe(false);
    expect(isDate(null)).toBe(false);
  });
});

describe("addDays", () => {
  it("crosses months and years", () => {
    expect(addDays("2026-10-30", 3)).toBe("2026-11-02");
    expect(addDays("2026-12-28", 7)).toBe("2027-01-04");
    expect(addDays("2027-01-04", -7)).toBe("2026-12-28");
  });

  it("does not lose a day when daylight saving time changes", () => {
    // Sat se u Srbiji pomera 25. 10. 2026. i 28. 3. 2027.
    expect(addDays("2026-10-24", 2)).toBe("2026-10-26");
    expect(addDays("2027-03-27", 2)).toBe("2027-03-29");
  });
});

describe("mondayOf", () => {
  it("returns the Monday of the same week", () => {
    expect(mondayOf("2026-10-05")).toBe("2026-10-05");
    expect(mondayOf("2026-10-07")).toBe("2026-10-05");
    expect(mondayOf("2026-10-11")).toBe("2026-10-05");
    expect(mondayOf("2026-10-12")).toBe("2026-10-12");
  });

  it("puts Sunday in the week that ends, across a year boundary too", () => {
    expect(mondayOf("2027-01-03")).toBe("2026-12-28");
  });
});

describe("today", () => {
  it("reads the date from the user's clock, not UTC", () => {
    expect(today(new Date(2026, 9, 5, 0, 30))).toBe("2026-10-05");
    expect(today(new Date(2026, 9, 5, 23, 30))).toBe("2026-10-05");
  });
});

describe("teachingWeeks", () => {
  it("start with the week of the first day and end with the week of the last", () => {
    expect(teachingWeeks(START, END)).toEqual({ first: "2026-10-05", last: "2027-01-11", count: 15 });
  });

  it("a one-day semester has one week", () => {
    expect(teachingWeeks("2026-10-07", "2026-10-07")).toEqual({ first: "2026-10-05", last: "2026-10-05", count: 1 });
  });
});

describe("teachingWeekOf", () => {
  it("returns the week of a day in the semester", () => {
    expect(teachingWeekOf("2026-11-19", START, END)).toBe("2026-11-16");
  });

  it("puts a day of the first week before the first teaching day in the first week", () => {
    expect(teachingWeekOf("2026-10-05", START, END)).toBe("2026-10-05");
  });

  it("gives the first week for a day before the semester and the last for a day after", () => {
    expect(teachingWeekOf("2026-09-01", START, END)).toBe("2026-10-05");
    expect(teachingWeekOf("2027-02-20", START, END)).toBe("2027-01-11");
  });
});

describe("weekNumber", () => {
  it("counts teaching weeks from 1", () => {
    expect(weekNumber(START, "2026-10-05")).toBe(1);
    expect(weekNumber(START, "2026-10-12")).toBe(2);
    expect(weekNumber(START, "2027-01-11")).toBe(15);
  });
});

describe("formatting", () => {
  it("writes day, month and year without leading zeros", () => {
    expect(formatDate("2026-10-05")).toBe("5. 10. 2026.");
    expect(formatDate("2027-01-15")).toBe("15. 1. 2027.");
  });

  it("writes a day in a header without the year", () => {
    expect(formatDay("2026-10-05")).toBe("5. 10.");
  });

  it("writes a week from Monday to Sunday with the year at the end", () => {
    expect(formatWeek("2026-10-05")).toBe("5. 10. – 11. 10. 2026.");
    expect(formatWeek("2026-12-28")).toBe("28. 12. – 3. 1. 2027.");
  });
});

describe("weekdayOf", () => {
  it("ponedeljak je 0, nedelja 6", () => {
    expect(weekdayOf("2026-10-05")).toBe(0);
    expect(weekdayOf("2026-10-11")).toBe(6);
  });
});
