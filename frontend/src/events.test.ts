import { describe, expect, it } from "vitest";

import {
  draftOf,
  eventDrop,
  eventLink,
  filterEvents,
  firstFree,
  freeRange,
  NEW_EVENT_ID,
  occupancyOf,
  paintSpan,
  placeBeside,
  resizeSpan,
  takenRooms,
  takenSlots,
  weekEventsLink,
  withDraft,
} from "./events";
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

describe("takenSlots", () => {
  it("skuplja slotove učionice u jednom danu", () => {
    const occupancy = [
      placement([], { day: 0, start: 2, duration: 2, roomId: 1 }),
      event({ day: 0, start: 6, duration: 1, roomId: 1 }),
      placement([], { day: 0, start: 0, roomId: 2 }),
      placement([], { day: 1, start: 9, roomId: 1 }),
    ];
    expect([...takenSlots(occupancy, 1, 0)]).toEqual([2, 3, 6]);
  });
});

describe("freeRange", () => {
  const taken = new Set([2, 3, 8]);

  it("ide do zauzetog slota sa obe strane", () => {
    expect(freeRange(taken, 5, 12)).toEqual({ from: 4, to: 7 });
  });

  it("ide do početka i do kraja dana", () => {
    expect(freeRange(taken, 0, 12)).toEqual({ from: 0, to: 1 });
    expect(freeRange(taken, 10, 12)).toEqual({ from: 9, to: 11 });
  });

  it("na zauzetom slotu i van dana nema opsega", () => {
    expect(freeRange(taken, 3, 12)).toBeNull();
    expect(freeRange(taken, 12, 12)).toBeNull();
  });
});

describe("paintSpan", () => {
  const range = { from: 4, to: 7 };

  it("klik bez povlačenja je jedan slot", () => {
    expect(paintSpan(5, 5, range)).toEqual({ start_slot: 5, duration_slots: 1 });
  });

  it("crta u oba smera od slota na kom je pritisnuto", () => {
    expect(paintSpan(5, 6, range)).toEqual({ start_slot: 5, duration_slots: 2 });
    expect(paintSpan(6, 4, range)).toEqual({ start_slot: 4, duration_slots: 3 });
  });

  it("staje na ivici slobodnog opsega", () => {
    expect(paintSpan(5, 11, range)).toEqual({ start_slot: 5, duration_slots: 3 });
    expect(paintSpan(5, 0, range)).toEqual({ start_slot: 4, duration_slots: 2 });
  });
});

describe("eventDrop", () => {
  const moving = event({ day: 0, start: 2, duration: 2, roomId: 1 });
  const others = [placement([], { day: 0, start: 5, duration: 2, roomId: 1 }), event({ day: 1, start: 2, roomId: 2 })];

  it("slobodan termin prima događaj", () => {
    expect(eventDrop(moving, { day: 0, slot: 3, roomId: 1 }, others, 12)).toBe("move");
    expect(eventDrop(moving, { day: 1, slot: 2, roomId: 1 }, others, 12)).toBe("move");
  });

  it("isto mesto nije pomeranje", () => {
    expect(eventDrop(moving, { day: 0, slot: 2, roomId: 1 }, others, 12)).toBe("same");
  });

  it("zauzeta učionica odbija događaj", () => {
    expect(eventDrop(moving, { day: 0, slot: 4, roomId: 1 }, others, 12)).toBe("taken");
    expect(eventDrop(moving, { day: 1, slot: 1, roomId: 2 }, others, 12)).toBe("taken");
  });

  it("događaj mora da stane u dan", () => {
    expect(eventDrop(moving, { day: 0, slot: 11, roomId: 1 }, others, 12)).toBe("outside");
  });
});

describe("resizeSpan", () => {
  const moving = { start_slot: 4, duration_slots: 2 };
  const range = { from: 2, to: 8 };

  it("kraj se produžava i skraćuje, a početak ostaje", () => {
    expect(resizeSpan(moving, "end", 8, range)).toEqual({ start_slot: 4, duration_slots: 4 });
    expect(resizeSpan(moving, "end", 5, range)).toEqual({ start_slot: 4, duration_slots: 1 });
  });

  it("početak se pomera, a kraj ostaje", () => {
    expect(resizeSpan(moving, "start", 3, range)).toEqual({ start_slot: 3, duration_slots: 3 });
    expect(resizeSpan(moving, "start", 5, range)).toEqual({ start_slot: 5, duration_slots: 1 });
  });

  it("ivica staje na susednom zauzetom terminu", () => {
    expect(resizeSpan(moving, "end", 12, range)).toEqual({ start_slot: 4, duration_slots: 5 });
    expect(resizeSpan(moving, "start", 0, range)).toEqual({ start_slot: 2, duration_slots: 4 });
  });

  it("događaj traje bar jedan slot", () => {
    expect(resizeSpan(moving, "end", 1, range)).toEqual({ start_slot: 4, duration_slots: 1 });
    expect(resizeSpan(moving, "start", 11, range)).toEqual({ start_slot: 5, duration_slots: 1 });
  });
});

describe("filterEvents", () => {
  const first = event({ day: 0, roomId: 1 });
  const second = event({ day: 2, roomId: 2 });
  const third = event({ day: 4, roomId: 1 });
  const all = [first, second, third];
  const none = { from: null, to: null, roomId: null };

  it("bez filtera vraća sve", () => {
    expect(filterEvents(all, none)).toEqual(all);
  });

  it("opseg datuma uključuje oba kraja", () => {
    expect(filterEvents(all, { ...none, from: "2026-10-14" })).toEqual([second, third]);
    expect(filterEvents(all, { ...none, to: "2026-10-14" })).toEqual([first, second]);
    expect(filterEvents(all, { ...none, from: "2026-10-13", to: "2026-10-15" })).toEqual([second]);
  });

  it("filtrira po učionici", () => {
    expect(filterEvents(all, { ...none, roomId: 1 })).toEqual([first, third]);
    expect(filterEvents(all, { from: "2026-10-13", to: null, roomId: 1 })).toEqual([third]);
  });
});

describe("veze", () => {
  it("događaj vodi u svoj dan zbirnog prikaza, u svojoj nedelji", () => {
    expect(eventLink({ id: 7, date: "2026-10-14", day: 2 })).toBe("/raspored?po=sve&nedelja=2026-10-12&dan=2&dogadjaj=7");
  });

  it("nedelja vodi na stranicu događaja sa svojim opsegom datuma", () => {
    expect(weekEventsLink("2026-10-12", "2026-10-18")).toBe("/dogadjaji?od=2026-10-12&do=2026-10-18");
    expect(weekEventsLink("2026-10-12", "2026-10-18", 4)).toBe("/dogadjaji?od=2026-10-12&do=2026-10-18&ucionica=4");
  });
});
