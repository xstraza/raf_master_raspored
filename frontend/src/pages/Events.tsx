import { useEffect, useLayoutEffect, useRef, useState, type FormEvent } from "react";

import { api, ApiError, type Event, type Room, type Schedule, type Semester } from "../api";
import { DeleteDialog, Field, RowActions } from "../components";
import { formatDate, isDate, mondayOf, weekdayOf } from "../dates";
import { dayName } from "../dayName";
import { occupancyOf, placeBeside, takenRooms, type EventDraft } from "../events";
import { s } from "../strings";
import { clock, slotMinute } from "../time";
import { useLoad } from "../useLoad";

const byName = (a: Room, b: Room) => a.name.localeCompare(b.name, "sr-Latn", { numeric: true });

/** Kad događaj počinje i kad se završava. Kraj je na pun sat, kao kod časa. */
export function eventTime(schedule: Schedule, event: Pick<Event, "start_slot" | "duration_slots">): string {
  const end = slotMinute(schedule, event.start_slot + event.duration_slots);
  return `${clock(slotMinute(schedule, event.start_slot))}–${clock(end - (end % 60))}`;
}

/** Atribut na događaju u rasporedu uz koji oblačić stoji. */
export const EVENT_ANCHOR = "data-event-anchor";

/**
 * Oblačić uz događaj u rasporedu, za unos i izmenu. Polja su u `draft`, koji drži roditelj,
 * da bi raspored crtao događaj tamo gde ga polja stavljaju. Ništa se ne čuva pre potvrde,
 * a Escape i klik van oblačića odbacuju izmene.
 */
export function EventPopover({
  semester,
  schedule,
  rooms,
  draft,
  onChange,
  onClose,
  onSaved,
  onDeleted,
}: {
  semester: Semester;
  /** Izabrana nedelja, iz koje se zna šta je zauzeto dok je datum u njoj. */
  schedule: Schedule;
  rooms: Room[];
  draft: EventDraft;
  onChange: (draft: EventDraft) => void;
  onClose: () => void;
  onSaved: (event: Event) => void;
  onDeleted: () => void;
}) {
  const ref = useRef<HTMLFormElement>(null);
  const [position, setPosition] = useState<{ left: number; top: number } | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [deleting, setDeleting] = useState(false);

  const validDate = isDate(draft.date);
  const monday = validDate ? mondayOf(draft.date) : null;
  const elsewhere = monday !== null && monday !== schedule.week?.start;
  // Zauzetost druge nedelje se učitava kad se datum premesti u nju.
  const other = useLoad(
    () => (elsewhere ? api.schedule(semester.id, monday) : Promise.resolve(null)),
    [semester.id, elsewhere ? monday : null],
  );
  const known = elsewhere ? (other.loading ? null : other.data) : schedule;
  const day = validDate ? weekdayOf(draft.date) : null;
  const taken =
    known && day !== null
      ? takenRooms(occupancyOf(known, draft.id), day, draft.start_slot, draft.duration_slots)
      : new Set<number>();
  const workingDay = day === null || schedule.days.includes(day);
  const problem = !workingDay
    ? s.schedule.events.notWorkingDay
    : taken.has(draft.room_id)
      ? s.schedule.events.roomTaken
      : null;

  // Oblačić prati događaj u rasporedu. Kad događaja nema na ekranu, ostaje gde je bio.
  useLayoutEffect(() => {
    function place() {
      const popover = ref.current;
      if (!popover) return;
      const anchor = document.querySelector(`[${EVENT_ANCHOR}]`);
      const next = anchor
        ? placeBeside(
            anchor.getBoundingClientRect(),
            popover.offsetWidth,
            popover.offsetHeight,
            window.innerWidth,
            window.innerHeight,
          )
        : null;
      setPosition((previous) => {
        const wanted = next ?? previous ?? { left: (window.innerWidth - popover.offsetWidth) / 2, top: 96 };
        return previous && previous.left === wanted.left && previous.top === wanted.top ? previous : wanted;
      });
    }
    place();
    window.addEventListener("scroll", place, true);
    window.addEventListener("resize", place);
    return () => {
      window.removeEventListener("scroll", place, true);
      window.removeEventListener("resize", place);
    };
  });

  // Nov događaj može da se postavi na termin koji nije na ekranu.
  useEffect(() => {
    document.querySelector(`[${EVENT_ANCHOR}]`)?.scrollIntoView({ block: "nearest" });
  }, []);

  useEffect(() => {
    function onPointerDown(event: PointerEvent) {
      const target = event.target as Element | null;
      if (!target || ref.current?.contains(target)) return;
      // Sam događaj i potvrda brisanja nisu „van oblačića”.
      if (target.closest(`[${EVENT_ANCHOR}], dialog`)) return;
      onClose();
    }
    function onKeyDown(event: KeyboardEvent) {
      if (event.key === "Escape" && !deleting) onClose();
    }
    window.addEventListener("pointerdown", onPointerDown);
    window.addEventListener("keydown", onKeyDown);
    return () => {
      window.removeEventListener("pointerdown", onPointerDown);
      window.removeEventListener("keydown", onKeyDown);
    };
  }, [onClose, deleting]);

  async function save(submitted: FormEvent) {
    submitted.preventDefault();
    if (problem || busy) return;
    setBusy(true);
    setError(null);
    const { id, ...input } = { ...draft, title: draft.title.trim() };
    try {
      onSaved(id === null ? await api.createEvent(semester.id, input) : await api.updateEvent(id, input));
    } catch (caught) {
      setError(caught instanceof ApiError && caught.message ? caught.message : s.saveError);
      setBusy(false);
    }
  }

  const slots = Array.from({ length: schedule.slots_per_day }, (_, slot) => slot);
  const longest = schedule.slots_per_day - draft.start_slot;

  return (
    <form
      ref={ref}
      className="event-popover"
      // Pre prvog merenja je proziran, a ne sakriven, da bi polje za naziv moglo da dobije fokus.
      style={position ? { left: position.left, top: position.top } : { left: 0, top: 0, opacity: 0 }}
      onSubmit={save}
      aria-label={draft.id === null ? s.schedule.events.add : s.schedule.events.edit}
    >
      <div className="form-fields">
        <div className="wide">
          <Field label={s.schedule.events.name}>
            <input
              value={draft.title}
              onChange={(change) => onChange({ ...draft, title: change.target.value })}
              required
              pattern=".*\S.*"
              maxLength={255}
              autoFocus
            />
          </Field>
        </div>
        <Field label={s.schedule.events.date}>
          <input
            type="date"
            required
            min={semester.start_date ?? undefined}
            max={semester.end_date ?? undefined}
            value={draft.date}
            onChange={(change) => onChange({ ...draft, date: change.target.value })}
          />
        </Field>
        <Field label={s.schedule.events.room}>
          <select value={draft.room_id} onChange={(change) => onChange({ ...draft, room_id: Number(change.target.value) })}>
            {[...rooms].sort(byName).map((room) => (
              <option key={room.id} value={room.id} disabled={taken.has(room.id) && room.id !== draft.room_id}>
                {taken.has(room.id) ? s.schedule.events.takenRoom(room.name) : room.name}
              </option>
            ))}
          </select>
        </Field>
        <Field label={s.schedule.events.start}>
          <select
            value={draft.start_slot}
            onChange={(change) => {
              const start_slot = Number(change.target.value);
              // Događaj koji više ne staje u dan se skraćuje.
              const duration_slots = Math.min(draft.duration_slots, schedule.slots_per_day - start_slot);
              onChange({ ...draft, start_slot, duration_slots });
            }}
          >
            {slots.map((slot) => (
              <option key={slot} value={slot}>
                {clock(slotMinute(schedule, slot))}
              </option>
            ))}
          </select>
        </Field>
        <Field label={s.schedule.events.duration}>
          <select
            value={draft.duration_slots}
            onChange={(change) => onChange({ ...draft, duration_slots: Number(change.target.value) })}
          >
            {Array.from({ length: longest }, (_, index) => index + 1).map((count) => (
              <option key={count} value={count}>
                {s.schedule.events.slots(count, eventTime(schedule, { ...draft, duration_slots: count }).split("–")[1])}
              </option>
            ))}
          </select>
        </Field>
      </div>
      {problem && <p className="message error">{problem}</p>}
      {error && <p className="message error">{error}</p>}
      <div className="dialog-actions">
        {draft.id !== null && (
          <button type="button" className="danger event-popover-delete" onClick={() => setDeleting(true)}>
            {s.delete}
          </button>
        )}
        <button type="button" onClick={onClose}>
          {s.cancel}
        </button>
        <button type="submit" className="primary" disabled={busy || problem !== null}>
          {s.save}
        </button>
      </div>
      {deleting && draft.id !== null && (
        <DeleteDialog
          question={s.schedule.events.confirmDelete(draft.title)}
          onDelete={async () => {
            await api.deleteEvent(draft.id!);
            onDeleted();
          }}
          onClose={() => setDeleting(false)}
        />
      )}
    </form>
  );
}

/** Događaji izabrane nedelje: spisak sa izmenom i brisanjem. Izmena otvara događaj u rasporedu. */
export function EventList({
  schedule,
  events,
  onEdit,
  onChange,
}: {
  schedule: Schedule;
  events: Event[];
  onEdit: (event: Event) => void;
  onChange: () => void;
}) {
  const [deleting, setDeleting] = useState<Event | null>(null);
  return (
    <details className="events" open={events.length > 0}>
      <summary>{s.schedule.events.title(events.length)}</summary>
      <p className="message">{s.schedule.events.hint}</p>
      {events.length === 0 ? (
        <p className="message">{s.schedule.events.empty}</p>
      ) : (
        <table>
          <thead>
            <tr>
              <th>{s.schedule.events.event}</th>
              <th>{s.schedule.events.when}</th>
              <th>{s.schedule.events.room}</th>
              <th />
            </tr>
          </thead>
          <tbody>
            {events.map((event) => (
              <tr key={event.id}>
                <td>{event.title}</td>
                <td title={formatDate(event.date)}>
                  {dayName(schedule, event.day)} · {eventTime(schedule, event)}
                </td>
                <td>{event.room.name}</td>
                <RowActions onEdit={() => onEdit(event)} onDelete={() => setDeleting(event)} />
              </tr>
            ))}
          </tbody>
        </table>
      )}
      {deleting && (
        <DeleteDialog
          question={s.schedule.events.confirmDelete(deleting.title)}
          onDelete={async () => {
            await api.deleteEvent(deleting.id);
            setDeleting(null);
            onChange();
          }}
          onClose={() => setDeleting(null)}
        />
      )}
    </details>
  );
}
