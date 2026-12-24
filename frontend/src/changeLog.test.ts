import { expect, test } from "vitest";

import { describe, formatMoment, kindLabel, type LogContext } from "./changeLog";

const context: LogContext = {
  rooms: new Map([
    [1, "U1"],
    [2, "RAF 3"],
  ]),
  grid: { first_slot_start: "09:15:00", slot_minutes: 60 },
};
const lines = (details: Record<string, unknown>, given = context, entity = "room") =>
  describe({ entity, details }, given);

test("vrsta izmene je na srpskom, a nepoznata ostaje kako je zapisana", () => {
  expect(kindLabel({ entity: "teacher", action: "update" })).toBe("Nastavnik: izmena");
  expect(kindLabel({ entity: "occurrence_change", action: "cancel" })).toBe("Termin časa: otkazivanje");
  expect(kindLabel({ entity: "login", action: "failed" })).toBe("login: failed");
});

test("vreme zapisa je datum i sat", () => {
  expect(formatMoment(new Date(2026, 11, 24, 9, 5).toISOString())).toBe("24. 12. 2026. 09:05");
});

test("pomeranje časa prikazuje dan, vreme i učionicu, bez polja koja se nisu promenila", () => {
  const details = { from: { day: 0, start_slot: 2, room_id: 1 }, to: { day: 3, start_slot: 2, room_id: 2 } };

  expect(lines(details)).toEqual(["Dan: Ponedeljak → Četvrtak", "Učionica: U1 → RAF 3"]);
});

test("bez mreže termina početak je redni broj termina, a nepoznata učionica njen broj", () => {
  const details = { from: { start_slot: 0, room_id: 1 }, to: { start_slot: 3, room_id: 9 } };

  expect(lines(details, { rooms: new Map(), grid: null })).toEqual([
    "Početak: 1. termin → 4. termin",
    "Učionica: učionica #1 → učionica #9",
  ]);
});

test("unos prikazuje popunjena polja", () => {
  const details = { name: "U1", capacity: 40, room_type: null, equipment: [] };

  expect(lines(details)).toEqual(["Naziv: U1", "Kapacitet: 40"]);
});

test("izmena nastavnika prevodi zvanje i ne prikazuje imejl", () => {
  const details = { from: { title: "assistant" }, to: { title: "teacher" }, email_changed: true };

  expect(lines(details, context, "teacher")).toEqual(["Zvanje: Saradnik → Nastavnik", "Imejl: promenjen"]);
});

test("naslov događaja je naziv, a ne zvanje", () => {
  const details = { title: "Gostujuće predavanje", date: "2026-10-05", start_slot: 0, duration_slots: 2, room_id: 1 };

  expect(lines(details, context, "event")).toEqual([
    "Naziv: Gostujuće predavanje",
    "Datum: 5. 10. 2026.",
    "Početak: 09:15",
    "Trajanje: 2 č.",
    "Učionica: U1",
  ]);
});

test("otkazan termin prikazuje datum, razlog i nadoknadu ako je ima", () => {
  const cancelled = { class_session_id: 7, original_date: "2026-10-05", reason: "Bolest", makeup: null };
  const moved = { ...cancelled, makeup: { date: "2026-10-09", start_slot: 1, room_id: 2 } };

  expect(lines(cancelled)).toEqual(["Datum termina: 5. 10. 2026.", "Razlog: Bolest"]);
  expect(lines(moved).at(-1)).toBe("Nadoknada: 9. 10. 2026., 10:15, RAF 3");
});

test("zakazana i uklonjena nadoknada vide se kao promena svih polja", () => {
  const makeup = { date: "2026-10-09", start_slot: 1, room_id: 2 };

  expect(lines({ from: null, to: makeup })).toEqual(["Datum: — → 9. 10. 2026.", "Početak: — → 10:15", "Učionica: — → RAF 3"]);
  expect(lines({ from: makeup, to: null })[0]).toBe("Datum: 9. 10. 2026. → —");
});

test("dostupnost prikazuje broj ćelija i da-ne vrednosti, bez identifikatora semestra", () => {
  const details = {
    semester_id: 1,
    from: { unavailable: 0, avoid: 2, prefer: 0, no_restrictions: true },
    to: { unavailable: 4, avoid: 2, prefer: 0, no_restrictions: false },
  };

  expect(lines(details)).toEqual(["Ćelija „ne može”: 0 → 4", "Bez ograničenja: da → ne"]);
});

test("spisak i nepoznato polje se prikazuju kako su zapisani", () => {
  expect(lines({ from: { study_programs: ["RN"] }, to: { study_programs: ["RI", "RN"] } })).toEqual([
    "Studijski programi: RN → RI, RN",
  ]);
  expect(lines({ novo_polje: "vrednost" })).toEqual(["novo_polje: vrednost"]);
});
