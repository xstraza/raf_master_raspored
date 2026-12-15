import { describe, expect, it } from "vitest";

import type { Placement, Room } from "./api";
import { busySlots, conflictsOf, dropAt, dropInRoom, openDays } from "./scheduleRules";
import { group, placement } from "./testing";

function room(id: number, roomType: string | null): Room {
  return { id, name: `Raf ${id}`, capacity: null, room_type: roomType, equipment: [] };
}

const lab = room(1, "računarska učionica");
const otherLab = room(2, "računarska učionica");
const hall = room(3, "amfiteatar");
const untyped = room(4, null);
const rooms = [lab, otherLab, hall, untyped];

function withTeacher(item: Placement, id: number): Placement {
  item.teacher = { id, first_name: "Ime", last_name: `Prezime ${id}` };
  return item;
}

// Čas koji se pomera: grupa 101, nastavnik 1, Raf 1, ponedeljak 0–2.
const g101 = group("101", "RN", 1);
const moving = withTeacher(placement([g101], { day: 0, start: 0, duration: 2, roomId: lab.id }), 1);
// Ista grupa, utorak 2–4.
const sameGroup = withTeacher(placement([g101], { day: 1, start: 2, duration: 2, roomId: hall.id }), 2);
// Isti nastavnik, utorak 6–7.
const sameTeacher = withTeacher(placement([group("201", "RN", 2)], { day: 1, start: 6, duration: 1, roomId: hall.id }), 1);
// Niko zajednički, ali u Raf 2 utorkom 0–3.
const stranger = withTeacher(placement([group("301", "RN", 3)], { day: 1, start: 0, duration: 3, roomId: otherLab.id }), 3);
const all = [moving, sameGroup, sameTeacher, stranger];

const busy = busySlots(conflictsOf(moving, all));

describe("conflictsOf and busySlots", () => {
  it("finds classes sharing the teacher or a group, and the slots they fill", () => {
    expect(conflictsOf(moving, all)).toEqual([sameGroup, sameTeacher]);
    expect(busy.get(1)).toEqual(new Set([2, 3, 6]));
    expect(busy.has(0)).toBe(false);
  });
});

describe("dropAt", () => {
  it("moves into the class's own room when it is free", () => {
    expect(dropAt(moving, { day: 1, slot: 0 }, busy, all, rooms, 12)).toEqual({ kind: "move" });
  });

  it("refuses a slot where the teacher or a group is busy", () => {
    expect(dropAt(moving, { day: 1, slot: 1 }, busy, all, rooms, 12).kind).toBe("invalid");
  });

  it("offers free rooms of the same type first when its own is taken", () => {
    const busyLab = withTeacher(placement([group("401", "RN", 4)], { day: 2, start: 0, duration: 2, roomId: lab.id }), 4);
    const drop = dropAt(moving, { day: 2, slot: 0 }, busy, [...all, busyLab], rooms, 12);
    expect(drop.kind === "chooseRoom" && drop.rooms.map((free) => free.id)).toEqual([otherLab.id, hall.id, untyped.id]);
  });
});

describe("dropInRoom", () => {
  const drop = (day: number, slot: number, roomId: number) =>
    dropInRoom(moving, { day, slot, roomId }, busy, all, rooms, 12);

  it("moves to a free room of the same type without a warning", () => {
    expect(drop(1, 0, lab.id)).toEqual({ kind: "move", warning: null });
    expect(drop(0, 4, otherLab.id)).toEqual({ kind: "move", warning: null });
  });

  it("warns about a room of another type but allows it", () => {
    expect(drop(0, 4, hall.id)).toEqual({ kind: "move", warning: { roomType: "amfiteatar" } });
  });

  it("does not warn when a room has no type", () => {
    expect(drop(0, 4, untyped.id)).toEqual({ kind: "move", warning: null });
  });

  it("refuses a slot where the teacher or a group is busy, in any room", () => {
    expect(drop(1, 3, lab.id)).toEqual({ kind: "invalid", reason: "people" });
    expect(drop(1, 5, hall.id)).toEqual({ kind: "invalid", reason: "people" });
  });

  it("refuses a room taken by anyone else, even when only the people are free", () => {
    expect(drop(1, 0, otherLab.id)).toEqual({ kind: "invalid", reason: "room" });
  });

  it("may overlap its own old slot", () => {
    expect(drop(0, 1, lab.id)).toEqual({ kind: "move", warning: null });
  });

  it("refuses a slot that does not fit in the day", () => {
    expect(drop(0, 11, lab.id)).toEqual({ kind: "invalid", reason: "outside" });
    expect(drop(0, -1, lab.id)).toEqual({ kind: "invalid", reason: "outside" });
  });
});

describe("openDays", () => {
  it("leaves out a day where the teacher or groups are busy all day", () => {
    // Grupa 101 je u sredu zauzeta ceo dan.
    const wholeDay = withTeacher(placement([g101], { day: 2, start: 0, duration: 12, roomId: hall.id }), 5);
    const items = [...all, wholeDay];
    const result = openDays(moving, busySlots(conflictsOf(moving, items)), items, rooms, [0, 1, 2, 3], 12);
    expect(result).toEqual(new Set([0, 1, 3]));
  });

  it("leaves out a day where every room is taken whenever the people are free", () => {
    const fullRooms = rooms.map((each) =>
      withTeacher(placement([group(`x${each.id}`, "SI", 1)], { day: 3, start: 0, duration: 12, roomId: each.id }), 10 + each.id),
    );
    const items = [moving, ...fullRooms];
    expect(openDays(moving, busySlots(conflictsOf(moving, items)), items, rooms, [0, 3], 12)).toEqual(new Set([0]));
  });

  it("needs the whole class to fit in the day", () => {
    const g501 = group("501", "RN", 4);
    const long = withTeacher(placement([g501], { duration: 12, roomId: lab.id }), 20);
    const busyMorning = withTeacher(placement([g501], { day: 1, start: 0, duration: 1, roomId: hall.id }), 21);
    const items = [long, busyMorning];
    expect(openDays(long, busySlots(conflictsOf(long, items)), items, rooms, [0, 1], 12)).toEqual(new Set([0]));
  });
});
