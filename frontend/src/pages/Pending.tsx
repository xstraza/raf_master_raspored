import { useState } from "react";

import {
  api,
  ApiError,
  type OccurrenceChange,
  type Placement,
  type PlacementChange,
  type Schedule,
  type Semester,
} from "../api";
import { Dialog, Field, FormDialog } from "../components";
import type { Target } from "../scheduleRules";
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

/** Termin izabrane nedelje koji je prevučen na novo mesto i čeka izbor: samo on, ili on i svi naredni. */
export type ScopeChoice = {
  placement: Placement;
  target: Target;
  room: Placement["room"];
  /** Upozorenje koje se prikazuje kad se pomeranje sačuva. */
  warning: string | null;
};

/** Pita da li se pomera samo prevučeni termin ili taj i svi naredni, pa čuva izabrano. */
export function ScopeDialog({
  semester,
  schedule,
  choice,
  onClose,
  onSaved,
}: {
  semester: Semester;
  schedule: Schedule;
  choice: ScopeChoice;
  onClose: () => void;
  onSaved: () => void;
}) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const { placement, target, room } = choice;
  const date = schedule.week!.days.find((candidate) => candidate.day === target.day)!.date;
  const moved = { ...placement, day: target.day, start_slot: target.slot };

  async function save(permanently: boolean) {
    setBusy(true);
    setError(null);
    try {
      if (permanently) {
        await api.movePermanently(semester.id, {
          class_session_id: placement.class_session_id,
          date: placement.date!,
          day: target.day,
          start_slot: target.slot,
          room_id: room.id,
        });
      } else {
        const makeup = { date, start_slot: target.slot, room_id: room.id };
        await api.cancelOccurrence(semester.id, placement.class_session_id, placement.date!, "", makeup);
      }
      onSaved();
    } catch (caught) {
      setError(caught instanceof ApiError && caught.message ? caught.message : s.schedule.moveError);
      setBusy(false);
    }
  }

  return (
    <Dialog title={s.schedule.permanent.title} onClose={onClose}>
      <p>
        {s.schedule.permanent.question(
          placement.course.name,
          `${s.schedule.days[target.day].toLowerCase()} ${formatDate(date)}`,
          timeOf(schedule, moved),
          room.name,
        )}
      </p>
      {error && <p className="message error">{error}</p>}
      <div className="dialog-actions">
        <button type="button" onClick={onClose}>
          {s.cancel}
        </button>
        <button type="button" disabled={busy} onClick={() => save(true)}>
          {s.schedule.permanent.allFollowing}
        </button>
        <button type="button" className="primary" disabled={busy} onClick={() => save(false)} autoFocus>
          {s.schedule.permanent.onlyThis}
        </button>
      </div>
    </Dialog>
  );
}

/** Trajna pomeranja semestra, sa brisanjem. */
export function PermanentList({ schedule, onChange }: { schedule: Schedule; onChange: () => void }) {
  const [error, setError] = useState<string | null>(null);
  const moves = schedule.permanent;
  if (moves.length === 0) return null;

  async function remove(move: PlacementChange) {
    setError(null);
    try {
      await api.deletePlacementChange(move.id);
      onChange();
    } catch (caught) {
      setError(caught instanceof ApiError && caught.message ? caught.message : s.schedule.permanent.deleteError);
    }
  }

  return (
    <details className="pending">
      <summary>{s.schedule.permanent.list(moves.length)}</summary>
      <p className="message">{s.schedule.permanent.listHint}</p>
      {error && <p className="message error">{error}</p>}
      <table>
        <thead>
          <tr>
            <th>{s.schedule.cancel.course}</th>
            <th>{s.schedule.cancel.teacher}</th>
            <th>{s.schedule.permanent.from}</th>
            <th>{s.schedule.permanent.slot}</th>
            <th>{s.schedule.cancel.room}</th>
            <th />
          </tr>
        </thead>
        <tbody>
          {moves.map(({ id, placement }, index) => (
            <tr key={id}>
              <td>
                {placement.course.name} · {s.allocations.classTypes[placement.class_type]}
                <br />
                <small>{placement.student_groups.map((group) => group.name).join(", ")}</small>
              </td>
              <td>
                {placement.teacher.first_name} {placement.teacher.last_name}
              </td>
              <td>{formatDate(placement.date!)}</td>
              <td>
                {s.schedule.days[placement.day]} {timeOf(schedule, placement)}
              </td>
              <td>{placement.room.name}</td>
              <td className="row-actions">
                <button type="button" onClick={() => remove(moves[index])}>
                  {s.delete}
                </button>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </details>
  );
}
