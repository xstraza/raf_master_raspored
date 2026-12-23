/** Unos i izmena događaja u rasporedu: nesačuvan događaj, zauzetost učionica i slobodni termini. */
import type { Event, EventInput, Room, Schedule } from "./api";
import { mondayOf } from "./dates";

/** Događaj koji se unosi ili menja, pre čuvanja. Nov događaj još nema id. */
export type EventDraft = EventInput & { id: number | null };

/** Id pod kojim se nov, nesačuvan događaj crta u rasporedu. Sačuvani događaji imaju pozitivan id. */
export const NEW_EVENT_ID = 0;

/** Sve što zauzima učionicu u nekom danu: čas, nadoknada ili događaj. */
export type Span = { day: number; start_slot: number; duration_slots: number; room: { id: number } };

/** Ono što se o događaju šalje serveru. */
export function inputOf(event: Event): EventInput {
  return {
    title: event.title,
    date: event.date,
    start_slot: event.start_slot,
    duration_slots: event.duration_slots,
    room_id: event.room.id,
  };
}

export function draftOf(event: Event): EventDraft {
  return { id: event.id, ...inputOf(event) };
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

/** Slotovi jednog dana u kojima je učionica zauzeta. */
export function takenSlots(occupancy: Span[], roomId: number, day: number): Set<number> {
  const taken = new Set<number>();
  for (const span of occupancy) {
    if (span.room.id !== roomId || span.day !== day) continue;
    for (let slot = span.start_slot; slot < span.start_slot + span.duration_slots; slot++) taken.add(slot);
  }
  return taken;
}

/** Slobodni slotovi oko jednog slota, od prvog do poslednjeg. */
export type FreeRange = { from: number; to: number };

/** Dokle se od slota može crtati a da se ne dodirne ništa zauzeto. Ništa ako je sam slot zauzet. */
export function freeRange(taken: Set<number>, slot: number, slotsPerDay: number): FreeRange | null {
  if (slot < 0 || slot >= slotsPerDay || taken.has(slot)) return null;
  let from = slot;
  let to = slot;
  while (from > 0 && !taken.has(from - 1)) from--;
  while (to < slotsPerDay - 1 && !taken.has(to + 1)) to++;
  return { from, to };
}

/**
 * Nacrtan događaj: od slota na kom je pritisnuto do slota pod pokazivačem, u bilo kom
 * smeru, ali samo unutar slobodnog opsega.
 */
export function paintSpan(pressed: number, current: number, range: FreeRange): { start_slot: number; duration_slots: number } {
  const start = Math.max(range.from, Math.min(pressed, current));
  const end = Math.min(range.to, Math.max(pressed, current));
  return { start_slot: start, duration_slots: end - start + 1 };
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

/** Ishod puštanja događaja koji se prevlači: pomera se, vraćen je gde je bio, učionica je zauzeta, ili ne staje u dan. */
export type EventDrop = "move" | "same" | "taken" | "outside";

/** `others` je sve što zauzima učionice osim samog događaja. Trajanje se pri pomeranju ne menja. */
export function eventDrop(
  event: Pick<Event, "day" | "start_slot" | "duration_slots" | "room">,
  target: { day: number; slot: number; roomId: number },
  others: Span[],
  slotsPerDay: number,
): EventDrop {
  if (target.slot < 0 || target.slot + event.duration_slots > slotsPerDay) return "outside";
  if (target.day === event.day && target.slot === event.start_slot && target.roomId === event.room.id) return "same";
  return takenRooms(others, target.day, target.slot, event.duration_slots).has(target.roomId) ? "taken" : "move";
}

/** Ivica događaja koja se povlači: početak ili kraj. */
export type Edge = "start" | "end";

/**
 * Događaj kome je jedna ivica povučena na granicu slota `boundary` (0 je početak dana).
 * Druga ivica ostaje. Ivica staje na kraju slobodnog opsega, a događaj traje bar jedan slot.
 */
export function resizeSpan(
  event: Pick<Event, "start_slot" | "duration_slots">,
  edge: Edge,
  boundary: number,
  range: FreeRange,
): { start_slot: number; duration_slots: number } {
  const end = event.start_slot + event.duration_slots;
  if (edge === "end") {
    const next = Math.max(event.start_slot + 1, Math.min(boundary, range.to + 1));
    return { start_slot: event.start_slot, duration_slots: next - event.start_slot };
  }
  const start = Math.max(range.from, Math.min(boundary, end - 1));
  return { start_slot: start, duration_slots: end - start };
}

/** Filteri stranice „Događaji”. Prazno znači bez tog filtera. Datumi su uključeni u opseg. */
export type EventFilter = { from: string | null; to: string | null; roomId: number | null };

export function filterEvents(events: Event[], filter: EventFilter): Event[] {
  return events.filter(
    (event) =>
      (filter.from === null || event.date >= filter.from) &&
      (filter.to === null || event.date <= filter.to) &&
      (filter.roomId === null || event.room.id === filter.roomId),
  );
}

/** Parametar adrese rasporeda sa događajem čiji oblačić treba otvoriti. */
export const EVENT_PARAM = "dogadjaj";

/** Adresa zbirnog prikaza dana u kom je događaj, sa otvorenim oblačićem tog događaja. */
export function eventLink(event: Pick<Event, "id" | "date" | "day">): string {
  return `/raspored?po=sve&nedelja=${mondayOf(event.date)}&dan=${event.day}&${EVENT_PARAM}=${event.id}`;
}

/** Adresa stranice „Događaji” sa događajima jedne nedelje, po želji samo u jednoj učionici. */
export function weekEventsLink(monday: string, sunday: string, roomId: number | null = null): string {
  return `/dogadjaji?od=${monday}&do=${sunday}${roomId === null ? "" : `&ucionica=${roomId}`}`;
}
