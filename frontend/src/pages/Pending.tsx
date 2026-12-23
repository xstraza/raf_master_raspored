import { useState } from "react";

import { api, ApiError, type OccurrenceChange, type Placement, type Schedule, type Semester } from "../api";
import { Field, FormDialog } from "../components";
import { formatDate } from "../dates";
import { s } from "../strings";
import { clock, slotMinute } from "../time";

/** Kad termin počinje i kad se završava. Kraj je na pun sat. */
export function timeOf(schedule: Schedule, placement: Placement): string {
  const end = slotMinute(schedule, placement.start_slot + placement.duration_slots);
  return `${clock(slotMinute(schedule, placement.start_slot))}–${clock(end - (end % 60))}`;
}

/** Potvrda otkazivanja jednog termina, sa razlogom po želji. */
export function CancelDialog({
  semester,
  schedule,
  placement,
  onClose,
  onSaved,
}: {
  semester: Semester;
  schedule: Schedule;
  /** Termin izabrane nedelje, sa datumom. */
  placement: Placement;
  onClose: () => void;
  onSaved: () => void;
}) {
  const [reason, setReason] = useState("");

  async function save() {
    await api.cancelOccurrence(semester.id, placement.class_session_id, placement.date!, reason);
    onSaved();
  }

  return (
    <FormDialog title={s.schedule.cancel.title} onSave={save} onClose={onClose}>
      <p className="wide">
        {s.schedule.cancel.question(placement.course.name, formatDate(placement.date!), timeOf(schedule, placement))}
      </p>
      <div className="wide">
        <Field label={s.schedule.cancel.reason}>
          <input value={reason} onChange={(event) => setReason(event.target.value)} maxLength={255} autoFocus />
        </Field>
      </div>
    </FormDialog>
  );
}

/** Otkazani termini semestra koji još nemaju nadoknadu. Vide se u svakoj nedelji. */
export function PendingList({ schedule, onChange }: { schedule: Schedule; onChange: () => void }) {
  const [error, setError] = useState<string | null>(null);
  const pending = schedule.pending;
  if (pending.length === 0) return null;

  async function restore(change: OccurrenceChange) {
    setError(null);
    try {
      await api.restoreOccurrence(change.id);
      onChange();
    } catch (caught) {
      setError(caught instanceof ApiError && caught.message ? caught.message : s.schedule.cancel.restoreError);
    }
  }

  return (
    <details className="pending" open>
      <summary>{s.schedule.cancel.pending(pending.length)}</summary>
      <p className="message">{s.schedule.cancel.pendingHint}</p>
      {error && <p className="message error">{error}</p>}
      <table>
        <thead>
          <tr>
            <th>{s.schedule.cancel.course}</th>
            <th>{s.schedule.cancel.teacher}</th>
            <th>{s.schedule.cancel.when}</th>
            <th>{s.schedule.cancel.room}</th>
            <th>{s.schedule.cancel.reasonColumn}</th>
            <th />
          </tr>
        </thead>
        <tbody>
          {pending.map((change) => (
            <tr key={change.id}>
              <td>
                {change.original.course.name} · {s.allocations.classTypes[change.original.class_type]}
                <br />
                <small>{change.original.student_groups.map((group) => group.name).join(", ")}</small>
              </td>
              <td>
                {change.original.teacher.first_name} {change.original.teacher.last_name}
              </td>
              <td>
                {s.schedule.days[change.original.day]} {formatDate(change.original.date!)}
                <br />
                {timeOf(schedule, change.original)}
              </td>
              <td>{change.original.room.name}</td>
              <td>{change.reason}</td>
              <td className="row-actions">
                <button type="button" onClick={() => restore(change)}>
                  {s.schedule.cancel.restore}
                </button>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </details>
  );
}
