/** Pravila ručnog pomeranja časa, zajednička za sve prikaze rasporeda. */
import type { Event, OccurrenceChange, Placement, Room, Unplaced } from "./api";

/** Dan i početni slot u koji se čas pomera. */
export type Target = { day: number; slot: number };

/**
 * Događaj kao zauzeće učionice u pravilima pomeranja. Nema nastavnika ni grupe,
 * pa ne zauzima ljude, a učionica mu je zauzeta kao da je čas.
 */
export function blocker(event: Event): Placement {
  return {
    id: -1_000_000_000 - event.id,
    class_session_id: 0,
    change_id: null,
    original_date: null,
    day: event.day,
    start_slot: event.start_slot,
    duration_slots: event.duration_slots,
    date: event.date,
    class_type: "lecture",
    course: { id: 0, name: event.title, study_semester: 0, study_programs: [] },
    teacher: { id: 0, first_name: "", last_name: "" },
    room: event.room,
    student_groups: [],
    locked: false,
  };
}

/**
 * Otkazan termin koji čeka nadoknadu, kao čas koji se prevlači na novo mesto.
 * Nosi id kakav će imati nadoknada, da se u drugoj nedelji ne bi pomešao sa
 * redovnim terminom istog časa, koji mu zauzima nastavnika i grupe.
 */
export function waiting(change: OccurrenceChange): Placement {
  return { ...change.original, id: -change.id, change_id: change.id, original_date: change.original.date };
}

/** Neraspoređen čas nema učionicu ni mesto u mreži. */
const NO_ROOM = 0;
/** Id-jevi ispod ovoga su neraspoređeni časovi, da se ne pomešaju sa smeštajima ni sa nadoknadama. */
const UNPLACED_IDS = -1_000_000_000;

/** Neraspoređen čas kao čas koji se prevlači iz trake u mrežu. */
export function unplacedAsPlacement(item: Unplaced): Placement {
  return {
    id: UNPLACED_IDS - item.class_session_id,
    class_session_id: item.class_session_id,
    change_id: null,
    original_date: null,
    day: -1,
    start_slot: 0,
    duration_slots: item.duration_slots,
    date: null,
    class_type: item.class_type,
    course: item.course,
    teacher: item.teacher,
    room: { id: NO_ROOM, name: "" },
    student_groups: item.student_groups,
    locked: false,
  };
}

export function isUnplaced(placement: Pick<Placement, "id">): boolean {
  return placement.id <= UNPLACED_IDS;
}

/** Da li dva časa dele nastavnika ili neku grupu, pa ne smeju da se preklope ni u kojoj učionici. */
export function sharePeople(a: Placement, b: Placement): boolean {
  return (
    a.teacher.id === b.teacher.id ||
    a.student_groups.some((group) => b.student_groups.some((other) => other.id === group.id))
  );
}

/** Drugi časovi verzije koji ne smeju da se preklope sa časom koji se pomera. */
export function conflictsOf(moving: Placement, placements: Placement[]): Placement[] {
  return placements.filter((other) => other.id !== moving.id && sharePeople(moving, other));
}

/** Zauzeti slotovi po danu: sve što časovi u sukobu zauzimaju. */
export function busySlots(conflicts: Placement[]): Map<number, Set<number>> {
  const busy = new Map<number, Set<number>>();
  for (const other of conflicts) {
    const slots = busy.get(other.day) ?? new Set<number>();
    for (let slot = other.start_slot; slot < other.start_slot + other.duration_slots; slot++) slots.add(slot);
    busy.set(other.day, slots);
  }
  return busy;
}

/** Da li čas staje u dan i ne preklapa se ni sa jednim zauzetim slotom. */
export function fits(moving: Placement, target: Target, busy: Map<number, Set<number>>, slotsPerDay: number): boolean {
  if (target.slot < 0 || target.slot + moving.duration_slots > slotsPerDay) return false;
  const slots = busy.get(target.day);
  for (let slot = target.slot; slot < target.slot + moving.duration_slots; slot++) {
    if (slots?.has(slot)) return false;
  }
  return true;
}

/** Da li je učionica slobodna za ceo čas u novom terminu. */
export function roomIsFree(roomId: number, moving: Placement, target: Target, placements: Placement[]): boolean {
  const end = target.slot + moving.duration_slots;
  return !placements.some(
    (other) =>
      other.id !== moving.id &&
      other.room.id === roomId &&
      other.day === target.day &&
      other.start_slot < end &&
      other.start_slot + other.duration_slots > target.slot,
  );
}

const byName = (a: Room, b: Room) => a.name.localeCompare(b.name, "sr-Latn", { numeric: true });

/** Ishod ispuštanja u prikazu po grupi ili nastavniku: čas ide u svoju učionicu, bira se druga, ili termin ne može. */
export type Drop = { kind: "move" } | { kind: "chooseRoom"; rooms: Room[] } | { kind: "invalid" };

/**
 * `wantedType` je tip učionice koji traži neraspoređen čas. Takav čas nema svoju učionicu,
 * pa se učionica uvek bira, a učionice traženog tipa se nude prve.
 */
export function dropAt(
  moving: Placement,
  target: Target,
  busy: Map<number, Set<number>>,
  placements: Placement[],
  rooms: Room[],
  slotsPerDay: number,
  wantedType: string | null = null,
): Drop {
  if (!fits(moving, target, busy, slotsPerDay)) return { kind: "invalid" };
  const unplaced = isUnplaced(moving);
  if (!unplaced && roomIsFree(moving.room.id, moving, target, placements)) return { kind: "move" };
  const type = unplaced ? wantedType : (rooms.find((room) => room.id === moving.room.id)?.room_type ?? null);
  const free = rooms
    .filter((room) => roomIsFree(room.id, moving, target, placements))
    // Učionice istog tipa kao dosadašnja prvo.
    .sort((a, b) => Number(b.room_type === type) - Number(a.room_type === type) || byName(a, b));
  return free.length > 0 ? { kind: "chooseRoom", rooms: free } : { kind: "invalid" };
}

/** Termin i učionica u mreži dana, gde se oboje bira jednim prevlačenjem. */
export type RoomTarget = Target & { roomId: number };

/**
 * Ishod ispuštanja u mreži dana. Zauzet nastavnik, grupa ili učionica se
 * odbija. Učionica drugog tipa je samo upozorenje, jer je to meko ograničenje.
 */
export type RoomDrop =
  | { kind: "move"; warning: { roomType: string } | null }
  | { kind: "invalid"; reason: "outside" | "people" | "room" };

export function dropInRoom(
  moving: Placement,
  target: RoomTarget,
  busy: Map<number, Set<number>>,
  placements: Placement[],
  rooms: Room[],
  slotsPerDay: number,
): RoomDrop {
  if (target.slot < 0 || target.slot + moving.duration_slots > slotsPerDay) return { kind: "invalid", reason: "outside" };
  if (!fits(moving, target, busy, slotsPerDay)) return { kind: "invalid", reason: "people" };
  if (!roomIsFree(target.roomId, moving, target, placements)) return { kind: "invalid", reason: "room" };
  const type = (id: number) => rooms.find((room) => room.id === id)?.room_type ?? null;
  const current = type(moving.room.id);
  const next = type(target.roomId);
  const differs = target.roomId !== moving.room.id && current !== null && next !== null && current !== next;
  return { kind: "move", warning: differs ? { roomType: next } : null };
}

/**
 * Dani u koje čas može da se pomeri: postoji sat u kom su nastavnik i grupe
 * slobodni i bar jedna učionica slobodna za ceo čas. Tip učionice se ne
 * gleda, jer je to samo upozorenje.
 */
export function openDays(
  moving: Placement,
  busy: Map<number, Set<number>>,
  placements: Placement[],
  rooms: Room[],
  days: number[],
  slotsPerDay: number,
): Set<number> {
  const open = new Set<number>();
  for (const day of days) {
    for (let slot = 0; slot + moving.duration_slots <= slotsPerDay && !open.has(day); slot++) {
      const target = { day, slot };
      if (fits(moving, target, busy, slotsPerDay) && rooms.some((room) => roomIsFree(room.id, moving, target, placements))) {
        open.add(day);
      }
    }
  }
  return open;
}
