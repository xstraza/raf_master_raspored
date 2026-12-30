import { describe, expect, it } from "vitest";
import type { ScheduleVersion } from "./api";
import { selectedVersion, versionLabel } from "./versions";

function version(id: number, status: ScheduleVersion["status"]): ScheduleVersion {
  return { id, name: `Verzija ${id}`, status, origin: "generated", created_at: "2026-12-30T09:00:00Z", placements: 0 };
}

describe("selectedVersion", () => {
  const withFinal = [version(1, "final"), version(3, "draft"), version(2, "draft")];

  it("ostavlja serveru da izabere konačnu kad izbora nema", () => {
    expect(selectedVersion(withFinal, null)).toBeNull();
  });

  it("uzima verziju iz adrese", () => {
    expect(selectedVersion(withFinal, "2")).toBe(2);
    expect(selectedVersion(withFinal, "1")).toBe(1);
  });

  it("odbacuje izbor koji nije verzija ovog semestra", () => {
    expect(selectedVersion(withFinal, "99")).toBeNull();
    expect(selectedVersion(withFinal, "abc")).toBeNull();
    expect(selectedVersion(withFinal, "")).toBeNull();
  });

  it("bez konačne verzije prikazuje najnoviji nacrt", () => {
    expect(selectedVersion([version(3, "draft"), version(2, "draft")], null)).toBe(3);
    expect(selectedVersion([version(3, "draft"), version(2, "draft")], "99")).toBe(3);
  });

  it("bez verzija ne bira ništa", () => {
    expect(selectedVersion([], "1")).toBeNull();
  });
});

describe("versionLabel", () => {
  it("uz naziv navodi stanje", () => {
    expect(versionLabel(version(1, "final"))).toBe("Verzija 1 (konačna)");
    expect(versionLabel(version(2, "draft"))).toBe("Verzija 2 (nacrt)");
  });
});
