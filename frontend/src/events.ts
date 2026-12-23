/** Unos i izmena događaja u rasporedu: nesačuvan događaj, zauzetost učionica i slobodni termini. */
import type { Event, EventInput, Room, Schedule } from "./api";

/** Događaj koji se unosi ili menja, pre čuvanja. Nov događaj još nema id. */
export type EventDraft = EventInput & { id: number | null };

/** Id pod kojim se nov, nesačuvan događaj crta u rasporedu. Sačuvani događaji imaju pozitivan id. */
export const NEW_EVENT_ID = 0;

/** Sve što zauzima učionicu u nekom danu: čas, nadoknada ili događaj. */
export type Span = { day: number; start_slot: number; duration_slots: number; room: { id: number } };

export function draftOf(event: Event): EventDraft {
  return {
    id: event.id,
    title: event.title,
    date: event.date,
    start_slot: event.start_slot,
    duration_slots: event.duration_slots,
    room_id: event.room.id,
  };
}

/** Šta u nedelji zauzima učionice, bez događaja koji se upravo menja. */
export function occupancyOf(schedule: Pick<Schedule, "placements" | "events">, ignoreEventId: number | null): Span[] {
  return [...schedule.placements, ...schedule.events.filter((event) => event.id !== ignoreEventId)];
}

/** Učionice u kojima se nešto preklapa sa zadatim terminom. */
export function takenRooms(occupancy: Span[], day: number, start: number, duration: number): Set<number> {
  const taken = new Set<number>();
  for (const span of occupancy) {
    if (span.day === day && span.start_slot < start + duration && span.start_slot + span.duration_slots > start) {
      taken.add(span.room.id);
    }
  }
  return taken;
}

/**
 * Prvi slobodan slot: redom po danima, pa po slotovima od `fromSlot`, pa po učionicama.
 * Ništa ako su sve zadate učionice zauzete u svim zadatim danima.
 */
export function firstFree(
  occupancy: Span[],
  roomIds: number[],
  days: number[],
  slotsPerDay: number,
  fromSlot = 0,
): { day: number; start_slot: number; room_id: number } | null {
  for (const day of days) {
    for (let slot = fromSlot; slot < slotsPerDay; slot++) {
      const taken = takenRooms(occupancy, day, slot, 1);
      const room_id = roomIds.find((id) => !taken.has(id));
      if (room_id !== undefined) return { day, start_slot: slot, room_id };
    }
  }
  return null;
}

/**
 * Događaji nedelje onako kako ih raspored crta dok se jedan unosi ili menja: on je tamo
 * gde ga polja stavljaju. Ako je premešten u drugu nedelju ili na dan van mreže, ne crta se.
 */
export function withDraft(
  events: Event[],
  draft: EventDraft | null,
  week: { date: string; day: number }[],
  rooms: Pick<Room, "id" | "name">[],
): Event[] {
  if (!draft) return events;
  const others = events.filter((event) => event.id !== draft.id);
  const day = week.find((candidate) => candidate.date === draft.date)?.day;
  const room = rooms.find((candidate) => candidate.id === draft.room_id);
  if (day === undefined || !room) return others;
  return [
    ...others,
    {
      id: draft.id ?? NEW_EVENT_ID,
      title: draft.title,
      date: draft.date,
      day,
      start_slot: draft.start_slot,
      duration_slots: draft.duration_slots,
      room: { id: room.id, name: room.name },
    },
  ];
}

type Box = { left: number; right: number; top: number; bottom: number };

/**
 * Gde stoji oblačić događaja: desno od događaja, ili levo, ispod, pa iznad, gde prvo staje.
 * Uvek ostaje ceo na ekranu, i kad je događaj delom van njega.
 */
export function placeBeside(
  anchor: Box,
  width: number,
  height: number,
  viewWidth: number,
  viewHeight: number,
  gap = 8,
): { left: number; top: number } {
  const within = (value: number, size: number, view: number) => Math.max(gap, Math.min(value, view - size - gap));
  const top = within(anchor.top, height, viewHeight);
  const left = within(anchor.left, width, viewWidth);
  if (anchor.right + gap + width <= viewWidth - gap) return { left: anchor.right + gap, top };
  if (anchor.left - gap - width >= gap) return { left: anchor.left - gap - width, top };
  if (anchor.bottom + gap + height <= viewHeight - gap) return { left, top: anchor.bottom + gap };
  return { left, top: within(anchor.top - gap - height, height, viewHeight) };
}
