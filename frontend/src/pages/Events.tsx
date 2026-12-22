import { useState } from "react";

import { api, type Event, type EventInput, type Room, type Schedule, type Semester } from "../api";
import { DeleteDialog, Field, FormDialog, RowActions } from "../components";
import { formatDate } from "../dates";
import { dayName } from "../dayName";
import { s } from "../strings";
import { clock, slotMinute } from "../time";

const byName = (a: Room, b: Room) => a.name.localeCompare(b.name, "sr-Latn", { numeric: true });

/** Kad događaj počinje i kad se završava. Kraj je na pun sat, kao kod časa. */
export function eventTime(schedule: Schedule, event: Pick<Event, "start_slot" | "duration_slots">): string {
  const end = slotMinute(schedule, event.start_slot + event.duration_slots);
  return `${clock(slotMinute(schedule, event.start_slot))}–${clock(end - (end % 60))}`;
}

/** Šta forma za novi događaj nudi: dan, sat i učionicu koji su trenutno otvoreni. */
export type EventDefaults = { date: string; start_slot: number; room_id: number | null };

export function EventForm({
  semester,
  schedule,
  rooms,
  event,
  defaults,
  onClose,
  onSaved,
}: {
  semester: Semester;
  schedule: Schedule;
  rooms: Room[];
  event: Event | null;
  defaults: EventDefaults;
  onClose: () => void;
  onSaved: () => void;
}) {
  const sorted = [...rooms].sort(byName);
  const [values, setValues] = useState<EventInput>({
    title: event?.title ?? "",
    date: event?.date ?? defaults.date,
    start_slot: event?.start_slot ?? defaults.start_slot,
    duration_slots: event?.duration_slots ?? Math.min(2, schedule.slots_per_day - defaults.start_slot),
    room_id: event?.room.id ?? defaults.room_id ?? sorted[0]?.id ?? 0,
  });
  const slots = Array.from({ length: schedule.slots_per_day }, (_, slot) => slot);
  const longest = schedule.slots_per_day - values.start_slot;

  async function save() {
    if (event) await api.updateEvent(event.id, values);
    else await api.createEvent(semester.id, values);
    onSaved();
  }

  return (
    <FormDialog title={event ? s.schedule.events.edit : s.schedule.events.add} onSave={save} onClose={onClose}>
      <div className="wide">
        <Field label={s.schedule.events.name}>
          <input
            value={values.title}
            onChange={(change) => setValues({ ...values, title: change.target.value })}
            required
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
          value={values.date}
          onChange={(change) => setValues({ ...values, date: change.target.value })}
        />
      </Field>
      <Field label={s.schedule.events.room}>
        <select value={values.room_id} onChange={(change) => setValues({ ...values, room_id: Number(change.target.value) })}>
          {sorted.map((room) => (
            <option key={room.id} value={room.id}>
              {room.name}
            </option>
          ))}
        </select>
      </Field>
      <Field label={s.schedule.events.start}>
        <select
          value={values.start_slot}
          onChange={(change) => {
            const start_slot = Number(change.target.value);
            // Događaj koji više ne staje u dan se skraćuje.
            const duration_slots = Math.min(values.duration_slots, schedule.slots_per_day - start_slot);
            setValues({ ...values, start_slot, duration_slots });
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
          value={values.duration_slots}
          onChange={(change) => setValues({ ...values, duration_slots: Number(change.target.value) })}
        >
          {Array.from({ length: longest }, (_, index) => index + 1).map((count) => (
            <option key={count} value={count}>
              {s.schedule.events.slots(count, eventTime(schedule, { ...values, duration_slots: count }).split("–")[1])}
            </option>
          ))}
        </select>
      </Field>
    </FormDialog>
  );
}

/** Događaji izabrane nedelje: spisak sa izmenom i brisanjem, i unos novog. */
export function EventList({
  schedule,
  onAdd,
  onEdit,
  onChange,
}: {
  schedule: Schedule;
  onAdd: () => void;
  onEdit: (event: Event) => void;
  onChange: () => void;
}) {
  const [deleting, setDeleting] = useState<Event | null>(null);
  const events = schedule.events;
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
      <button type="button" onClick={onAdd}>
        {s.schedule.events.add}
      </button>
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
