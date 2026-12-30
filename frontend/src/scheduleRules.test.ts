import { describe, expect, it } from "vitest";

import type { Placement, Room } from "./api";
import {
  blocker,
  busySlots,
  conflictsOf,
  dropAt,
  dropInRoom,
  isUnplaced,
  openDays,
  roomIsFree,
  unplacedAsPlacement,
  waiting,
} from "./scheduleRules";
import { event, group, placement } from "./testing";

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

describe("unplaced class", () => {
  const item = {
    class_session_id: 77,
    duration_slots: 2,
    class_type: "lecture" as const,
    course: moving.course,
    teacher: moving.teacher,
    student_groups: moving.student_groups,
    required_room_type: hall.room_type,
    reason: null,
  };
  const dragged = unplacedAsPlacement(item);

  it("is told apart from placements and makeups", () => {
    expect(isUnplaced(dragged)).toBe(true);
    expect(isUnplaced(moving)).toBe(false);
    expect(isUnplaced({ id: -5 })).toBe(false);
    expect([dragged.class_session_id, dragged.duration_slots]).toEqual([77, 2]);
  });

  it("always asks for a room and offers rooms of the wanted type first", () => {
    const drop = dropAt(dragged, { day: 3, slot: 0 }, new Map(), all, rooms, 12, hall.room_type);
    expect(drop.kind === "chooseRoom" && drop.rooms[0].id).toBe(hall.id);
    expect(drop.kind === "chooseRoom" && drop.rooms.length).toBe(rooms.length);
  });

  it("is refused where its teacher or a group is busy", () => {
    const taken = busySlots(conflictsOf(dragged, all));
    expect(dropAt(dragged, { day: 1, slot: 2 }, taken, all, rooms, 12).kind).toBe("invalid");
    expect(dropAt(dragged, { day: 0, slot: 0 }, taken, all, rooms, 12).kind).toBe("invalid");
  });

  it("is not offered a room that is taken", () => {
    const drop = dropAt(dragged, { day: 1, slot: 0 }, new Map(), all, rooms, 12);
    expect(drop.kind === "chooseRoom" && drop.rooms.some((room) => room.id === otherLab.id)).toBe(false);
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

describe("events and waiting occurrences in the rules", () => {
  const moving = placement([group("101", "RN", 1)], { day: 3, start: 0, duration: 2, roomId: lab.id });

  it("an event takes its room but nobody's time", () => {
    const guest = blocker(event({ day: 0, start: 2, duration: 2, roomId: lab.id }));
    expect(conflictsOf(moving, [guest])).toEqual([]);
    expect(roomIsFree(lab.id, moving, { day: 0, slot: 1 }, [guest])).toBe(false);
    expect(roomIsFree(lab.id, moving, { day: 0, slot: 4 }, [guest])).toBe(true);
    expect(roomIsFree(otherLab.id, moving, { day: 0, slot: 1 }, [guest])).toBe(true);
  });

  it("a class dropped onto an event is offered another room", () => {
    const guest = blocker(event({ day: 0, start: 0, duration: 2, roomId: lab.id }));
    const drop = dropAt(moving, { day: 0, slot: 0 }, new Map(), [guest], rooms, 12);
    expect(drop.kind).toBe("chooseRoom");
    expect(drop.kind === "chooseRoom" && drop.rooms.map((free) => free.id)).toEqual([otherLab.id, hall.id, untyped.id]);
  });

  it("a class cannot be dropped into the room of an event in the day grid", () => {
    const guest = blocker(event({ day: 0, start: 0, duration: 2, roomId: hall.id }));
    const drop = dropInRoom(moving, { day: 0, slot: 1, roomId: hall.id }, new Map(), [guest], rooms, 12);
    expect(drop).toEqual({ kind: "invalid", reason: "room" });
  });

  it("a waiting occurrence is blocked by the regular class of the same course in another week", () => {
    const regular = { ...moving, date: "2026-10-22" };
    const cancelled = waiting({ id: 7, reason: null, original: { ...moving, date: "2026-10-15" }, makeup: null, no_makeup: false, status: "pending" });
    expect(cancelled).toMatchObject({ id: -7, change_id: 7, original_date: "2026-10-15" });
    expect(conflictsOf(cancelled, [regular])).toEqual([regular]);
    expect(dropAt(cancelled, { day: 3, slot: 1 }, busySlots([regular]), [regular], rooms, 12).kind).toBe("invalid");
    expect(dropAt(cancelled, { day: 3, slot: 2 }, busySlots([regular]), [regular], rooms, 12).kind).toBe("move");
  });

  it("two events and a class never look like the same thing", () => {
    const ids = [blocker(event()), blocker(event()), moving].map((item) => item.id);
    expect(new Set(ids).size).toBe(3);
  });
});
