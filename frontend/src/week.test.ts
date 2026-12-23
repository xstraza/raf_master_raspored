import { describe, expect, it } from "vitest";

import type { Room } from "./api";
import { event, group, placement } from "./testing";
import {
  eventRunsAt,
  intensity,
  matches,
  NO_FILTER,
  pressure,
  readFilter,
  segments,
  totals,
  weekCells,
  writeFilter,
  type Cell,
} from "./week";

function room(id: number, roomType: string | null = "amfiteatar"): Room {
  return { id, name: `Raf ${id}`, capacity: null, room_type: roomType, equipment: [] };
}

const rn1 = () => group("101", "RN", 1);
const si2 = () => group("211", "SI", 2);

describe("matches", () => {
  it("lets everything through without a filter", () => {
    expect(matches(placement([si2()]), NO_FILTER)).toBe(true);
  });

  it("needs program and year to fit the same group", () => {
    const shared = placement([rn1(), si2()]);
    expect(matches(shared, { programs: ["SI"], years: [2] })).toBe(true);
    expect(matches(shared, { programs: ["SI"], years: [1] })).toBe(false);
  });

  it("shows a shared class under every program it has", () => {
    const shared = placement([rn1(), si2()]);
    expect(matches(shared, { programs: ["RN"], years: [] })).toBe(true);
    expect(matches(shared, { programs: ["SI"], years: [] })).toBe(true);
    expect(matches(shared, { programs: ["RI"], years: [] })).toBe(false);
  });

  it("matches repeaters by their course", () => {
    const repeaters = placement([group("BP - ponovci", null, null)], { coursePrograms: ["RI"], studySemester: 3 });
    expect(matches(repeaters, { programs: ["RI"], years: [2] })).toBe(true);
  });

  it("leaves master out of a year filter", () => {
    expect(matches(placement([group("1sm1", "MS", 1)]), { programs: [], years: [1] })).toBe(false);
  });

  it("leaves a class of unknown program out of any filter", () => {
    expect(matches(placement([group("MCF", null, null)], { coursePrograms: [] }), { programs: [], years: [1] })).toBe(
      false,
    );
  });
});

describe("filter in the address", () => {
  it("reads programs and years", () => {
    expect(readFilter(new URLSearchParams("po=sve&program=RN,SI&godina=2,x,3"))).toEqual({
      programs: ["RN", "SI"],
      years: [2, 3],
    });
  });

  it("writes it back and drops empty parts", () => {
    const params = writeFilter(new URLSearchParams("po=sve&godina=1"), { programs: ["RN"], years: [] });
    expect(params.toString()).toBe("po=sve&program=RN");
  });
});

describe("weekCells", () => {
  const rooms = [room(1), room(2), room(3), room(9, "online")];

  it("counts occupied rooms of the building in every hour a class lasts", () => {
    const placements = [
      placement([rn1()], { day: 0, start: 1, duration: 2, roomId: 1 }),
      placement([si2()], { day: 0, start: 2, duration: 1, roomId: 2 }),
      placement([si2()], { day: 0, start: 2, duration: 1, roomId: 9 }),
    ];
    const cells = weekCells(placements, [0, 1], 4, rooms, NO_FILTER);
    expect(cells[0].map((cell) => cell.occupied)).toEqual([0, 1, 2, 0]);
    expect(cells[0][2].total).toBe(3);
    expect(cells[0][2].shown).toHaveLength(3);
    expect(cells[1].every((cell) => cell.occupied === 0)).toBe(true);
  });

  it("counts rooms by all classes but shows only the matching ones", () => {
    const placements = [
      placement([rn1()], { start: 0, duration: 1, roomId: 1 }),
      placement([si2()], { start: 0, duration: 1, roomId: 2 }),
    ];
    const [[cell]] = weekCells(placements, [0], 1, rooms, { programs: ["SI"], years: [] });
    expect(cell.occupied).toBe(2);
    expect(cell.shown.map((shown) => shown.student_groups[0].name)).toEqual(["211"]);
  });
});

function cell(occupied: number, total: number, shown = 0): Cell {
  return { day: 0, slot: 0, occupied, total, shown: Array.from({ length: shown }, () => placement([rn1()])) };
}

describe("pressure", () => {
  it("warns when two rooms or fewer are free", () => {
    expect(pressure(cell(28, 28))).toBe("full");
    expect(pressure(cell(26, 28))).toBe("almost");
    expect(pressure(cell(25, 28))).toBe(null);
    expect(pressure(cell(0, 0))).toBe(null);
  });
});

describe("intensity", () => {
  it("is the share of occupied rooms without a filter", () => {
    const one = cell(7, 28);
    expect(intensity(one, [[one]], NO_FILTER)).toBe(0.25);
  });

  it("is relative to the fullest cell with a filter", () => {
    const low = cell(20, 28, 1);
    const high = cell(5, 28, 4);
    const filter = { programs: ["RN"], years: [] };
    expect(intensity(low, [[low, high]], filter)).toBe(0.25);
    expect(intensity(cell(0, 28), [[cell(0, 28)]], filter)).toBe(0);
  });
});

describe("segments", () => {
  it("groups classes by program in a fixed order, shared ones last", () => {
    const shown = [
      placement([si2()]),
      placement([rn1(), si2()]),
      placement([group("301", "RN", 3)]),
      placement([rn1()]),
      placement([group("MCF", null, null)], { coursePrograms: [] }),
    ];
    expect(segments(shown)).toEqual([
      { program: "RN", count: 2 },
      { program: "SI", count: 1 },
      { program: null, count: 2 },
    ]);
  });

  it("keeps one program across years together", () => {
    expect(segments([placement([group("101", "RN", 1), group("301", "RN", 3)])])).toEqual([{ program: "RN", count: 1 }]);
  });
});

describe("totals", () => {
  it("counts a class once per day and in every hour it lasts", () => {
    const long = placement([rn1()], { day: 0, start: 0, duration: 2 });
    const other = placement([si2()], { day: 1, start: 1, duration: 1, roomId: 2 });
    const cells = weekCells([long, other], [0, 1], 3, [room(1), room(2)], NO_FILTER);
    expect(totals(cells)).toEqual({ byDay: [1, 1], bySlot: [1, 2, 0] });
  });
});

describe("events in the week", () => {
  it("an event runs from its first slot to its last, on its day only", () => {
    const guest = event({ day: 1, start: 3, duration: 2 });
    expect([2, 3, 4, 5].map((slot) => eventRunsAt(guest, 1, slot))).toEqual([false, true, true, false]);
    expect(eventRunsAt(guest, 0, 3)).toBe(false);
  });

  it("counts a room taken by an event as occupied", () => {
    const rooms = [room(1), room(2), room(3)];
    const lecture = placement([rn1()], { day: 0, start: 0, duration: 2, roomId: 1 });
    const cells = weekCells([lecture], [0], 3, rooms, NO_FILTER, [event({ day: 0, start: 1, duration: 2, roomId: 2 })]);
    expect(cells[0].map((cell) => cell.occupied)).toEqual([1, 2, 1]);
  });

  it("does not count an event among the classes", () => {
    const cells = weekCells([], [0], 2, [room(1)], NO_FILTER, [event({ roomId: 1 })]);
    expect(cells[0].map((cell) => cell.shown)).toEqual([[], []]);
    expect(cells[0].map((cell) => cell.occupied)).toEqual([1, 1]);
  });

  it("does not count an event in a room outside the building", () => {
    const cells = weekCells([], [0], 1, [room(1), room(9, "online")], NO_FILTER, [event({ roomId: 9 })]);
    expect(cells[0][0]).toMatchObject({ occupied: 0, total: 1 });
  });
});
