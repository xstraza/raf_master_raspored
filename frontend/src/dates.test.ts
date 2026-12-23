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
  weekNumber,
} from "./dates";

// Nastava počinje u sredu 7. 10. 2026. i završava se u utorak 12. 1. 2027.
const START = "2026-10-07";
const END = "2027-01-12";

describe("isDate", () => {
  it("prihvata samo datum koji postoji", () => {
    expect(isDate("2026-10-05")).toBe(true);
    expect(isDate("2026-02-30")).toBe(false);
    expect(isDate("2026-13-01")).toBe(false);
    expect(isDate("tipska")).toBe(false);
    expect(isDate("5. 10. 2026.")).toBe(false);
    expect(isDate(null)).toBe(false);
  });
});

describe("addDays", () => {
  it("prelazi mesec i godinu", () => {
    expect(addDays("2026-10-30", 3)).toBe("2026-11-02");
    expect(addDays("2026-12-28", 7)).toBe("2027-01-04");
    expect(addDays("2027-01-04", -7)).toBe("2026-12-28");
  });

  it("ne gubi dan kad se menja letnje vreme", () => {
    // Sat se u Srbiji pomera 25. 10. 2026. i 28. 3. 2027.
    expect(addDays("2026-10-24", 2)).toBe("2026-10-26");
    expect(addDays("2027-03-27", 2)).toBe("2027-03-29");
  });
});

describe("mondayOf", () => {
  it("vraća ponedeljak iste nedelje", () => {
    expect(mondayOf("2026-10-05")).toBe("2026-10-05");
    expect(mondayOf("2026-10-07")).toBe("2026-10-05");
    expect(mondayOf("2026-10-11")).toBe("2026-10-05");
    expect(mondayOf("2026-10-12")).toBe("2026-10-12");
  });

  it("nedelja pripada nedelji koja se završava, i preko granice godine", () => {
    expect(mondayOf("2027-01-03")).toBe("2026-12-28");
  });
});

describe("today", () => {
  it("čita datum po satu korisnika, a ne po UTC", () => {
    expect(today(new Date(2026, 9, 5, 0, 30))).toBe("2026-10-05");
    expect(today(new Date(2026, 9, 5, 23, 30))).toBe("2026-10-05");
  });
});

describe("teachingWeeks", () => {
  it("počinje nedeljom prvog dana i završava se nedeljom poslednjeg", () => {
    expect(teachingWeeks(START, END)).toEqual({ first: "2026-10-05", last: "2027-01-11", count: 15 });
  });

  it("semestar od jednog dana ima jednu nedelju", () => {
    expect(teachingWeeks("2026-10-07", "2026-10-07")).toEqual({ first: "2026-10-05", last: "2026-10-05", count: 1 });
  });
});

describe("teachingWeekOf", () => {
  it("vraća nedelju dana koji je u semestru", () => {
    expect(teachingWeekOf("2026-11-19", START, END)).toBe("2026-11-16");
  });

  it("dan prve nedelje pre prvog dana nastave je u prvoj nedelji", () => {
    expect(teachingWeekOf("2026-10-05", START, END)).toBe("2026-10-05");
  });

  it("dan pre semestra daje prvu, a dan posle semestra poslednju nedelju", () => {
    expect(teachingWeekOf("2026-09-01", START, END)).toBe("2026-10-05");
    expect(teachingWeekOf("2027-02-20", START, END)).toBe("2027-01-11");
  });
});

describe("weekNumber", () => {
  it("broji nastavne nedelje od 1", () => {
    expect(weekNumber(START, "2026-10-05")).toBe(1);
    expect(weekNumber(START, "2026-10-12")).toBe(2);
    expect(weekNumber(START, "2027-01-11")).toBe(15);
  });
});

describe("ispis datuma", () => {
  it("piše dan, mesec i godinu bez vodećih nula", () => {
    expect(formatDate("2026-10-05")).toBe("5. 10. 2026.");
    expect(formatDate("2027-01-15")).toBe("15. 1. 2027.");
  });

  it("dan u zaglavlju je bez godine", () => {
    expect(formatDay("2026-10-05")).toBe("5. 10.");
  });

  it("nedelja je od ponedeljka do nedelje, sa godinom na kraju", () => {
    expect(formatWeek("2026-10-05")).toBe("5. 10. – 11. 10. 2026.");
    expect(formatWeek("2026-12-28")).toBe("28. 12. – 3. 1. 2027.");
  });
});
