import { describe, expect, it } from "vitest";

import { formatDate } from "./dates";

describe("formatDate", () => {
  it("piše dan, mesec i godinu bez vodećih nula", () => {
    expect(formatDate("2026-10-05")).toBe("5. 10. 2026.");
    expect(formatDate("2027-01-15")).toBe("15. 1. 2027.");
  });
});
