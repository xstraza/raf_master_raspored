import { useState } from "react";

import { api, ApiError, type Semester } from "../api";
import { Field, FormDialog } from "../components";
import { formatDate } from "../dates";
import { s } from "../strings";
import { NonTeachingPeriods } from "./NonTeachingPeriods";

/**
 * Stanje semestra iznad rasporeda: pokretanje, opseg datuma, neradni periodi i poništavanje pokretanja.
 * `onChange` se zove kad se promeni semestar, a `onDatesChange` kad se promeni ono što važi po datumima.
 */
export function SemesterBar({
  semester,
  onChange,
  onDatesChange,
}: {
  semester: Semester;
  onChange: () => void;
  onDatesChange: () => void;
}) {
  const [open, setOpen] = useState(false);
  const [startDate, setStartDate] = useState("");
  const [endDate, setEndDate] = useState("");
  const [error, setError] = useState<string | null>(null);

  async function start() {
    await api.startSemester(semester.id, startDate, endDate);
    setOpen(false);
    onChange();
  }

  async function stop() {
    setError(null);
    try {
      await api.stopSemester(semester.id);
      onChange();
    } catch (caught) {
      setError(caught instanceof ApiError && caught.message ? caught.message : s.saveError);
    }
  }

  return (
    <div className="semester-bar">
      {semester.start_date && semester.end_date ? (
        <>
          <p className="message">
            {s.schedule.semester.started(formatDate(semester.start_date), formatDate(semester.end_date))}
          </p>
          <button type="button" onClick={stop}>
            {s.schedule.semester.stop}
          </button>
        </>
      ) : (
        <>
          <p className="message">{s.schedule.semester.notStarted}</p>
          <button type="button" onClick={() => setOpen(true)}>
            {s.schedule.semester.start}
          </button>
        </>
      )}
      {error && <p className="message error">{error}</p>}
      {semester.start_date && <NonTeachingPeriods semester={semester} onChange={onDatesChange} />}
      {open && (
        <FormDialog title={s.schedule.semester.start} onSave={start} onClose={() => setOpen(false)}>
          <p className="wide">{s.schedule.semester.startHint}</p>
          <Field label={s.schedule.semester.startDate}>
            <input type="date" required value={startDate} onChange={(event) => setStartDate(event.target.value)} />
          </Field>
          <Field label={s.schedule.semester.endDate}>
            <input
              type="date"
              required
              min={startDate || undefined}
              value={endDate}
              onChange={(event) => setEndDate(event.target.value)}
            />
          </Field>
        </FormDialog>
      )}
    </div>
  );
}
