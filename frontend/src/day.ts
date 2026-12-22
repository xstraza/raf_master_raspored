import type { Event, Placement, Room } from "./api";
import { eventRunsAt, matches, runsAt, type Filter } from "./week";

const byName = (a: string, b: string) => a.localeCompare(b, "sr-Latn", { numeric: true });

/** Zgrada iz naziva učionice: „Raf 12” je u zgradi Raf, „Rg7” u zgradi Rg. */
function prefix(room: Room): string {
  return (room.name.match(/^\p{L}+/u)?.[0] ?? room.name).toLowerCase();
}

/** Učionice jedne zgrade. Zgrada bez naziva skuplja učionice koje nisu ni u jednoj. */
export type Building = { name: string | null; rooms: Room[] };

/**
 * Učionice po zgradama: najveća zgrada prvo, učionice po nazivu. Onlajn
 * učionica i učionice jedine u svojoj zgradi idu u ostale, na kraju.
 */
export function buildings(rooms: Room[]): Building[] {
  const found = new Map<string, Room[]>();
  const other: Room[] = [];
  for (const room of rooms) {
    if (room.room_type === "online") {
      other.push(room);
      continue;
    }
    const key = prefix(room);
    found.set(key, [...(found.get(key) ?? []), room]);
  }
  const result: Building[] = [];
  for (const group of found.values()) {
    if (group.length === 1) other.push(group[0]);
    else result.push({ name: group[0].name.match(/^\p{L}+/u)?.[0] ?? group[0].name, rooms: group });
  }
  result.sort((a, b) => b.rooms.length - a.rooms.length || byName(a.name!, b.name!));
  for (const building of result) building.rooms.sort((a, b) => byName(a.name, b.name));
  if (other.length > 0) result.push({ name: null, rooms: other.sort((a, b) => byName(a.name, b.name)) });
  return result;
}

/** Sve o jednom satu jednog dana: šta traje, šta je slobodno, ko je zauzet. */
export type Hour = {
  /** Časovi koji odgovaraju filteru, redom učionica kao u mreži dana. */
  shown: Placement[];
  /** Ostali časovi u tom satu, istim redom. */
  others: Placement[];
  /** Događaji u tom satu. Filter na njih ne utiče, jer nisu ničiji časovi. */
  events: Event[];
  /** Učionice bez časa i bez događaja, po zgradama kao u mreži dana. Filter na njih ne utiče. */
  free: Room[];
  teachers: number;
  groups: number;
};

export function hour(
  placements: Placement[],
  rooms: Room[],
  day: number,
  slot: number,
  filter: Filter,
  events: Event[] = [],
): Hour {
  const ordered = buildings(rooms).flatMap((building) => building.rooms);
  const position = new Map(ordered.map((room, index) => [room.id, index]));
  // Redom kao u mreži dana. Učionica koje nema u spisku ide na kraj.
  const running = placements
    .filter((placement) => runsAt(placement, day, slot))
    .sort(
      (a, b) =>
        (position.get(a.room.id) ?? ordered.length) - (position.get(b.room.id) ?? ordered.length) ||
        byName(a.room.name, b.room.name),
    );
  const booked = events
    .filter((event) => eventRunsAt(event, day, slot))
    .sort((a, b) => (position.get(a.room.id) ?? ordered.length) - (position.get(b.room.id) ?? ordered.length));
  const taken = new Set([...running.map((placement) => placement.room.id), ...booked.map((event) => event.room.id)]);
  return {
    events: booked,
    shown: running.filter((placement) => matches(placement, filter)),
    others: running.filter((placement) => !matches(placement, filter)),
    free: ordered.filter((room) => !taken.has(room.id)),
    teachers: new Set(running.map((placement) => placement.teacher.id)).size,
    groups: new Set(running.flatMap((placement) => placement.student_groups.map((group) => group.id))).size,
  };
}
