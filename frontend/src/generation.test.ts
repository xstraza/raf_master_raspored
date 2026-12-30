import { describe, expect, it } from "vitest";

import type { GenerationRun } from "./api";
import {
  baseLabel,
  blockedTeachers,
  comparison,
  elapsedSeconds,
  formatDuration,
  isActive,
  limitSeconds,
  outcomeLabel,
  progressLabel,
  ruleLabel,
  ruleRows,
  seedOf,
} from "./generation";

function run(values: Partial<GenerationRun> = {}): GenerationRun {
  return {
    id: 1,
    semester_id: 1,
    status: "queued",
    settings: { time_limit_seconds: 60, seed: 7, max_steps: null, mode: "scratch", base_version_id: null },
    error_message: null,
    result: null,
    created_at: "2026-12-30T09:00:00Z",
    started_at: null,
    finished_at: null,
    schedule_version: null,
    ...values,
  };
}

const result: NonNullable<GenerationRun["result"]> = {
  outcome: "complete",
  placed: 376,
  unplaced: [],
  score: 2786,
  hard_violations: 0,
  rules: {
    teaching_day: { penalty: 2538, units: 423 },
    prefer: { penalty: 24, units: 8 },
    daily_limit: { penalty: 88, units: 44 },
    nepoznato: { penalty: 24, units: 1 },
  },
};

describe("isActive", () => {
  it("prati pokretanja koja čekaju ili traju", () => {
    expect(["queued", "running", "done", "failed", "cancelled"].map((status) => isActive({ status } as GenerationRun))).toEqual([
      true,
      true,
      false,
      false,
      false,
    ]);
  });
});

describe("formatDuration", () => {
  it("piše minute i sekunde", () => {
    expect([0, 5.9, 60, 65, 600].map(formatDuration)).toEqual(["0:00", "0:05", "1:00", "1:05", "10:00"]);
    expect(formatDuration(-3)).toBe("0:00");
  });
});

describe("elapsedSeconds", () => {
  const clock = { serverNow: "2026-12-30T09:00:42Z", receivedAt: 1_000_000 };

  it("nema vremena dok pokretanje ne počne", () => {
    expect(elapsedSeconds(run(), clock, 1_000_000)).toBeNull();
  });

  it("meri od vremena servera i dodaje vreme od poslednjeg odgovora", () => {
    const running = run({ status: "running", started_at: "2026-12-30T09:00:00Z" });
    expect(elapsedSeconds(running, clock, 1_000_000)).toBe(42);
    expect(elapsedSeconds(running, clock, 1_001_500)).toBe(43.5);
  });

  it("ne zavisi od toga koliko je sati na računaru korisnika", () => {
    const running = run({ status: "running", started_at: "2026-12-30T09:00:00Z" });
    // Sat korisnika kasni ceo dan: važno je samo koliko je prošlo od odgovora.
    const yesterday = { serverNow: clock.serverNow, receivedAt: 500 };
    expect(elapsedSeconds(running, yesterday, 2_500)).toBe(44);
    expect(elapsedSeconds(running, yesterday, 0)).toBe(42);
  });

  it("završeno pokretanje traje od početka do kraja", () => {
    const done = run({ status: "done", started_at: "2026-12-30T09:00:00Z", finished_at: "2026-12-30T09:00:20.500Z" });
    expect(elapsedSeconds(done, clock, 9_999_999)).toBe(20.5);
  });

  it("prekinuto u toku nema početak, pa nema ni trajanje", () => {
    expect(elapsedSeconds(run({ status: "cancelled", finished_at: "2026-12-30T09:00:05Z" }), clock, 0)).toBeNull();
  });
});

describe("progressLabel", () => {
  const clock = { serverNow: "2026-12-30T09:00:42Z", receivedAt: 0 };

  it("prikazuje proteklo vreme prema ograničenju", () => {
    expect(progressLabel(run({ status: "running", started_at: "2026-12-30T09:00:00Z" }), clock, 0)).toBe("0:42 / 1:00");
    expect(progressLabel(run(), clock, 0)).toBe("— / 1:00");
  });

  it("dok traje ne prelazi ograničenje", () => {
    const running = run({ status: "running", started_at: "2026-12-30T08:58:00Z" });
    expect(progressLabel(running, clock, 0)).toBe("1:00 / 1:00");
  });

  it("završeno prikazuje koliko je stvarno trajalo", () => {
    const done = run({ status: "done", started_at: "2026-12-30T09:00:00Z", finished_at: "2026-12-30T09:01:01Z" });
    expect(progressLabel(done, clock, 0)).toBe("1:01 / 1:00");
  });
});

describe("limitSeconds", () => {
  it("sabira minute i sekunde", () => {
    expect(limitSeconds(1, 0)).toBe(60);
    expect(limitSeconds(0, 10)).toBe(10);
    expect(limitSeconds(10, 0)).toBe(600);
  });

  it("odbija vreme van granica i neispravan unos", () => {
    expect(limitSeconds(0, 9)).toBeNull();
    expect(limitSeconds(10, 1)).toBeNull();
    expect(limitSeconds(1, 60)).toBeNull();
    expect(limitSeconds(-1, 30)).toBeNull();
    expect(limitSeconds(1.5, 0)).toBeNull();
    expect(limitSeconds(Number.NaN, 0)).toBeNull();
  });
});

describe("seedOf", () => {
  it("prazno polje ostavlja izbor serveru", () => {
    expect(seedOf("")).toBeNull();
    expect(seedOf("  ")).toBeNull();
  });

  it("čita ceo broj u granicama", () => {
    expect(seedOf("0")).toBe(0);
    expect(seedOf(" 42 ")).toBe(42);
    expect(seedOf("2147483647")).toBe(2147483647);
  });

  it("odbija sve ostalo", () => {
    expect(["-1", "1.5", "abc", "2147483648"].map(seedOf)).toEqual([undefined, undefined, undefined, undefined]);
  });
});

describe("outcomeLabel", () => {
  it("završeno pokretanje prikazuje ocenu i broj neraspoređenih", () => {
    expect(outcomeLabel(run({ status: "done", result }))).toBe("ocena 2786");
    const partial = { ...result, unplaced: [{ class_session_id: 1, name: "Čas", reason: "Nema mesta." }] };
    expect(outcomeLabel(run({ status: "done", result: partial }))).toBe("ocena 2786 · neraspoređenih časova: 1");
  });

  it("neuspelo prikazuje poruku", () => {
    expect(outcomeLabel(run({ status: "failed", error_message: "Podaci su promenjeni." }))).toBe("Podaci su promenjeni.");
    expect(outcomeLabel(run({ status: "failed" }))).toBe("Generisanje nije uspelo.");
  });

  it("ostala stanja nemaju ishod", () => {
    expect(["queued", "running", "cancelled"].map((status) => outcomeLabel(run({ status } as GenerationRun)))).toEqual([
      "—",
      "—",
      "—",
    ]);
  });
});

describe("ruleRows", () => {
  it("ređa pravila po kazni i imenuje ih", () => {
    expect(ruleRows(result)).toEqual([
      { label: "Nastavni dani", units: 423, penalty: 2538 },
      { label: "Dnevna granica", units: 44, penalty: 88 },
      { label: "nepoznato", units: 1, penalty: 24 },
      { label: "Van termina „želi”", units: 8, penalty: 24 },
    ]);
  });
});

describe("ruleLabel", () => {
  it("imenuje meka i tvrda pravila, a nepoznato ostavlja kako je zapisano", () => {
    expect(ruleLabel("teaching_day")).toBe("Nastavni dani");
    expect(ruleLabel("room_overlap")).toBe("Dva časa u istoj učionici");
    expect(ruleLabel("nesto_novo")).toBe("nesto_novo");
  });
});

describe("baseLabel", () => {
  const settings = run().settings;

  it("je prazan bez polazne verzije", () => {
    expect(baseLabel(settings)).toBeNull();
  });

  it("navodi naziv polazne verzije i režim", () => {
    const based = { ...settings, base_version_id: 4, base_version_name: "Trenutni raspored" };
    expect(baseLabel(based)).toBe("Trenutni raspored · ispočetka");
    expect(baseLabel({ ...based, mode: "improve" })).toBe("Trenutni raspored · doradi");
  });

  it("ne ostaje bez naziva kad ga pokretanje ne nosi", () => {
    expect(baseLabel({ ...settings, base_version_id: 4 })).toBe("obrisana verzija · ispočetka");
  });
});

describe("comparison", () => {
  it("je prazno bez polazne verzije i za starija pokretanja", () => {
    expect(comparison(result)).toEqual([]);
    expect(comparison({ ...result, locked: 0, base: null })).toEqual([]);
  });

  it("navodi ocenu polazne verzije i broj zaključanih časova", () => {
    const base = { placed: 376, score: 4083, hard_violations: 0 };
    expect(comparison({ ...result, locked: 12, base })).toEqual(["Polazna verzija: ocena 4083", "Zaključanih časova: 12"]);
    expect(comparison({ ...result, locked: 0, base })).toEqual(["Polazna verzija: ocena 4083"]);
  });

  it("navodi tvrde prekršaje polazne verzije kad ih ima", () => {
    const base = { placed: 376, score: 4083, hard_violations: 3 };
    expect(comparison({ ...result, locked: 0, base })).toEqual(["Polazna verzija: ocena 4083 · tvrdih prekršaja: 3"]);
  });
});

describe("blockedTeachers", () => {
  const row = (last_name: string, ...levels: ("error" | "warning")[]) =>
    ({
      teacher: { id: 1, first_name: "Ana", last_name },
      findings: levels.map((level) => ({ level, message: "" })),
    }) as unknown as Parameters<typeof blockedTeachers>[0]["teachers"][number];

  it("navodi samo nastavnike sa greškom", () => {
    const teachers = [row("Anić", "error", "warning"), row("Babić", "warning"), row("Cvetić")];
    expect(blockedTeachers({ teachers })).toEqual(["Ana Anić"]);
  });

  it("je prazno kad grešaka nema", () => {
    expect(blockedTeachers({ teachers: [row("Babić", "warning")] })).toEqual([]);
  });
});
