import { describe, expect, it } from "vitest";

import { draftOf, firstFree, NEW_EVENT_ID, occupancyOf, placeBeside, takenRooms, withDraft } from "./events";
import { event, placement } from "./testing";

const week = [0, 1, 2, 3, 4].map((day) => ({ day, date: `2026-10-${12 + day}` }));
const rooms = [1, 2, 3].map((id) => ({ id, name: `Raf ${id}` }));

describe("takenRooms", () => {
  const occupancy = [placement([], { day: 0, start: 2, duration: 2, roomId: 1 }), event({ day: 0, start: 4, roomId: 2 })];

  it("nalazi učionice u kojima se nešto preklapa sa terminom", () => {
    expect([...takenRooms(occupancy, 0, 3, 2)]).toEqual([1, 2]);
  });

  it("termin koji se samo dodiruje nije preklapanje", () => {
    expect(takenRooms(occupancy, 0, 0, 2).size).toBe(0);
    expect([...takenRooms(occupancy, 0, 4, 1)]).toEqual([2]);
  });

  it("drugi dan ne smeta", () => {
    expect(takenRooms(occupancy, 1, 2, 2).size).toBe(0);
  });
});

describe("occupancyOf", () => {
  it("izostavlja događaj koji se menja", () => {
    const own = event({ start: 0 });
    const other = event({ start: 4 });
    const lesson = placement([]);
    expect(occupancyOf({ placements: [lesson], events: [own, other] }, own.id)).toEqual([lesson, other]);
    expect(occupancyOf({ placements: [lesson], events: [own, other] }, null)).toHaveLength(3);
  });
});

describe("firstFree", () => {
  it("uzima prvi slot u kom je učionica slobodna", () => {
    const occupancy = [placement([], { day: 0, start: 0, duration: 3, roomId: 1 })];
    expect(firstFree(occupancy, [1], [0, 1], 12)).toEqual({ day: 0, start_slot: 3, room_id: 1 });
  });

  it("u istom slotu uzima prvu slobodnu učionicu po zadatom redu", () => {
    const occupancy = [placement([], { day: 0, start: 0, duration: 3, roomId: 1 })];
    expect(firstFree(occupancy, [1, 2], [0], 12)).toEqual({ day: 0, start_slot: 0, room_id: 2 });
  });

  it("počinje od zadatog slota", () => {
    expect(firstFree([], [1], [0], 12, 5)).toEqual({ day: 0, start_slot: 5, room_id: 1 });
  });

  it("prelazi u naredni dan kad je dan pun", () => {
    const occupancy = [event({ day: 0, start: 0, duration: 12, roomId: 1 })];
    expect(firstFree(occupancy, [1], [0, 1], 12)).toEqual({ day: 1, start_slot: 0, room_id: 1 });
  });

  it("ne nalazi ništa kad je sve zauzeto", () => {
    const occupancy = [event({ day: 0, start: 0, duration: 12, roomId: 1 })];
    expect(firstFree(occupancy, [1], [0], 12)).toBeNull();
  });
});

describe("withDraft", () => {
  it("bez unosa vraća događaje kakvi jesu", () => {
    const events = [event()];
    expect(withDraft(events, null, week, rooms)).toBe(events);
  });

  it("događaj koji se menja crta tamo gde ga polja stavljaju", () => {
    const saved = event({ day: 0, start: 0, roomId: 1 });
    const other = event({ day: 1 });
    const draft = { ...draftOf(saved), date: "2026-10-14", start_slot: 5, room_id: 2, title: "Novo" };
    expect(withDraft([saved, other], draft, week, rooms)).toEqual([
      other,
      { ...saved, title: "Novo", date: "2026-10-14", day: 2, start_slot: 5, room: { id: 2, name: "Raf 2" } },
    ]);
  });

  it("nov događaj dodaje pod posebnim id-jem", () => {
    const draft = { id: null, title: "", date: "2026-10-12", start_slot: 1, duration_slots: 1, room_id: 3 };
    const [added] = withDraft([], draft, week, rooms);
    expect(added).toMatchObject({ id: NEW_EVENT_ID, day: 0, start_slot: 1, room: { id: 3 } });
  });

  it("događaj premešten u drugu nedelju se ne crta", () => {
    const saved = event();
    expect(withDraft([saved], { ...draftOf(saved), date: "2026-10-20" }, week, rooms)).toEqual([]);
  });
});

describe("placeBeside", () => {
  const box = (left: number, top: number, width = 100, height = 50) => ({ left, top, right: left + width, bottom: top + height });

  it("staje desno od događaja kad ima mesta", () => {
    expect(placeBeside(box(100, 100), 300, 200, 1000, 800)).toEqual({ left: 208, top: 100 });
  });

  it("staje levo kad desno nema mesta", () => {
    expect(placeBeside(box(800, 100), 300, 200, 1000, 800)).toEqual({ left: 492, top: 100 });
  });

  it("staje ispod kad nema mesta ni levo ni desno", () => {
    expect(placeBeside(box(100, 100, 800), 300, 200, 1000, 800)).toEqual({ left: 100, top: 158 });
  });

  it("staje iznad kad nema mesta ni ispod", () => {
    expect(placeBeside(box(100, 600, 800), 300, 200, 1000, 800)).toEqual({ left: 100, top: 392 });
  });

  it("ostaje na ekranu kad je događaj ispod njegove ivice", () => {
    expect(placeBeside(box(100, 900), 300, 200, 1000, 800)).toEqual({ left: 208, top: 592 });
  });
});
