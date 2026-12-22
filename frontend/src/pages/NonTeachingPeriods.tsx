import { useState } from "react";

import { api, type NonTeachingPeriod, type NonTeachingPeriodInput, type Semester } from "../api";
import { DeleteDialog, Field, FormDialog, RowActions } from "../components";
import { formatDate } from "../dates";
import { s } from "../strings";
import { useLoad } from "../useLoad";

function PeriodForm({
  semester,
  period,
  onClose,
  onSaved,
}: {
  semester: Semester;
  period: NonTeachingPeriod | null;
  onClose: () => void;
  onSaved: () => void;
}) {
  const [values, setValues] = useState<NonTeachingPeriodInput>({
    label: period?.label ?? "",
    from_date: period?.from_date ?? "",
    to_date: period?.to_date ?? "",
  });
  const range = { min: semester.start_date ?? undefined, max: semester.end_date ?? undefined };

  async function save() {
    if (period) await api.updateNonTeachingPeriod(period.id, values);
    else await api.createNonTeachingPeriod(semester.id, values);
    onSaved();
  }

  return (
    <FormDialog title={period ? s.schedule.nonTeaching.edit : s.schedule.nonTeaching.add} onSave={save} onClose={onClose}>
      <div className="wide">
        <Field label={s.schedule.nonTeaching.label}>
          <input
            value={values.label}
            onChange={(event) => setValues({ ...values, label: event.target.value })}
            required
            maxLength={255}
            autoFocus
          />
        </Field>
      </div>
      <Field label={s.schedule.nonTeaching.fromDate}>
        <input
          type="date"
          required
          {...range}
          value={values.from_date}
          // Praznik je jedan dan, pa poslednji dan prati prvi dok se ne unese.
          onChange={(event) =>
            setValues({ ...values, from_date: event.target.value, to_date: values.to_date || event.target.value })
          }
        />
      </Field>
      <Field label={s.schedule.nonTeaching.toDate}>
        <input
          type="date"
          required
          min={values.from_date || range.min}
          max={range.max}
          value={values.to_date}
          onChange={(event) => setValues({ ...values, to_date: event.target.value })}
        />
      </Field>
    </FormDialog>
  );
}

/** Neradni periodi pokrenutog semestra: spisak, unos, izmena i brisanje. */
export function NonTeachingPeriods({ semester, onChange }: { semester: Semester; onChange: () => void }) {
  const periods = useLoad(() => api.nonTeachingPeriods(semester.id), [semester.id]);
  const [editing, setEditing] = useState<NonTeachingPeriod | "new" | null>(null);
  const [deleting, setDeleting] = useState<NonTeachingPeriod | null>(null);
  const items = periods.data ?? [];

  function changed() {
    periods.reload();
    onChange();
  }

  return (
    <details className="non-teaching">
      <summary>{s.schedule.nonTeaching.title(items.length)}</summary>
      <p className="message">{s.schedule.nonTeaching.hint}</p>
      {periods.failed && <p className="message error">{s.loadError}</p>}
      {items.length === 0 && !periods.failed ? (
        <p className="message">{s.schedule.nonTeaching.empty}</p>
      ) : (
        <table>
          <tbody>
            {items.map((period) => (
              <tr key={period.id}>
                <td>{period.label}</td>
                <td>
                  {period.from_date === period.to_date
                    ? formatDate(period.from_date)
                    : `${formatDate(period.from_date)} – ${formatDate(period.to_date)}`}
                </td>
                <RowActions onEdit={() => setEditing(period)} onDelete={() => setDeleting(period)} />
              </tr>
            ))}
          </tbody>
        </table>
      )}
      <button type="button" onClick={() => setEditing("new")}>
        {s.schedule.nonTeaching.add}
      </button>
      {editing && (
        <PeriodForm
          semester={semester}
          period={editing === "new" ? null : editing}
          onClose={() => setEditing(null)}
          onSaved={() => {
            setEditing(null);
            changed();
          }}
        />
      )}
      {deleting && (
        <DeleteDialog
          question={s.schedule.nonTeaching.confirmDelete(deleting.label)}
          onDelete={async () => {
            await api.deleteNonTeachingPeriod(deleting.id);
            setDeleting(null);
            changed();
          }}
          onClose={() => setDeleting(null)}
        />
      )}
    </details>
  );
}
