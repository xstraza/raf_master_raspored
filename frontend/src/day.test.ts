import { describe, expect, it } from "vitest";

import type { Room } from "./api";
import { buildings, hour } from "./day";
import { event, group, placement } from "./testing";
import { NO_FILTER } from "./week";

let nextRoom = 100;

function room(name: string, roomType: string | null = "amfiteatar"): Room {
  return { id: nextRoom++, name, capacity: null, room_type: roomType, equipment: [] };
}

describe("buildings", () => {
  it("groups rooms by the start of their name, largest building first, in natural order", () => {
    const rooms = [room("Raf 10"), room("Rg 2"), room("Raf 2"), room("Rg7"), room("Raf 1"), room("Kolarac 1")];
    const result = buildings([...rooms, room("Kolarac 2")]);
    expect(result.map((building) => [building.name, building.rooms.map((r) => r.name)])).toEqual([
      ["Raf", ["Raf 1", "Raf 2", "Raf 10"]],
      ["Kolarac", ["Kolarac 1", "Kolarac 2"]],
      ["Rg", ["Rg 2", "Rg7"]],
    ]);
  });

  it("puts single rooms and the online room among the others, last", () => {
    const result = buildings([room("Raf 1"), room("Raf 2"), room("Nordeus", null), room("RAF Online", "online")]);
    expect(result.map((building) => [building.name, building.rooms.map((r) => r.name)])).toEqual([
      ["Raf", ["Raf 1", "Raf 2"]],
      [null, ["Nordeus", "RAF Online"]],
    ]);
  });
});

describe("hour", () => {
  const rooms = [room("Raf 1"), room("Raf 2"), room("Raf 10"), room("RAF Online", "online")];
  const [raf1, raf2, raf10, online] = rooms;
  const rn = placement([group("101", "RN", 1), group("102", "RN", 1)], { start: 0, duration: 2, roomId: raf10.id });
  rn.room = { id: raf10.id, name: raf10.name };
  const si = placement([group("211", "SI", 2)], { start: 1, duration: 1, roomId: raf1.id });
  si.room = { id: raf1.id, name: raf1.name };
  si.teacher = { id: 2, first_name: "Druga", last_name: "Osoba" };
  const later = placement([group("301", "RN", 3)], { start: 3, duration: 1, roomId: raf2.id });

  it("lists classes running then by room and the free rooms", () => {
    const result = hour([rn, si, later], rooms, 0, 1, NO_FILTER);
    expect(result.shown).toEqual([si, rn]);
    expect(result.others).toEqual([]);
    expect(result.free).toEqual([raf2, online]);
    expect([result.teachers, result.groups]).toEqual([2, 3]);
  });

  it("splits classes by the filter but keeps free rooms whole", () => {
    const result = hour([rn, si], rooms, 0, 1, { programs: ["SI"], years: [] });
    expect(result.shown).toEqual([si]);
    expect(result.others).toEqual([rn]);
    expect(result.free).toEqual([raf2, online]);
  });

  it("orders classes like the rows of the day grid, by building", () => {
    const kolarac = [room("Kolarac 1"), room("Kolarac 2")];
    const inKolarac = placement([group("401", "RN", 4)], { start: 1, duration: 1 });
    inKolarac.room = { id: kolarac[0].id, name: kolarac[0].name };
    expect(hour([inKolarac, si, rn], [...rooms, ...kolarac], 0, 1, NO_FILTER).shown).toEqual([si, rn, inKolarac]);
  });

  it("ignores other days", () => {
    expect(hour([rn, si], rooms, 1, 1, NO_FILTER).shown).toEqual([]);
  });

  it("lists events of the hour and takes their rooms out of the free ones", () => {
    const guest = event({ start: 1, duration: 2, roomId: raf2.id });
    const result = hour([rn, si], rooms, 0, 1, NO_FILTER, [guest, event({ start: 5, roomId: online.id })]);
    expect(result.events).toEqual([guest]);
    expect(result.free).toEqual([online]);
    expect(result.shown).toEqual([si, rn]);
  });

  it("keeps events when a filter hides the classes", () => {
    const guest = event({ start: 1, roomId: raf2.id });
    const result = hour([rn, si], rooms, 0, 1, { programs: ["SI"], years: [] }, [guest]);
    expect(result.events).toEqual([guest]);
    expect(result.free).toEqual([online]);
  });
});
