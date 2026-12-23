import { useState } from "react";
import { Link } from "react-router";

import { api, ApiError, type ChangeStatus, type OccurrenceChange, type Placement, type Schedule } from "../api";
import { filterChanges, filterOptions, NO_FILTER, weekLink, type ChangeFilter, type Option } from "../changes";
import { Field, numberOrNull } from "../components";
import { formatDate } from "../dates";
import { s } from "../strings";
import { useLoad } from "../useLoad";
import { timeOf } from "./Pending";

const STATUSES: ChangeStatus[] = ["pending", "scheduled", "made_up", "no_makeup"];

function Select({
  label,
  value,
  options,
  onChange,
}: {
  label: string;
  value: number | null;
  options: Option[];
  onChange: (value: number | null) => void;
}) {
  return (
    <Field label={label}>
      <select value={value ?? ""} onChange={(event) => onChange(numberOrNull(event.target.value))}>
        <option value="">{s.all}</option>
        {options.map((option) => (
          <option key={option.id} value={option.id}>
            {option.label}
          </option>
        ))}
      </select>
    </Field>
  );
}

/** Datum i vreme termina kao veza ka toj nedelji u rasporedu nastavnika, i učionica. */
function Slot({ schedule, placement }: { schedule: Schedule; placement: Placement }) {
  return (
    <>
      <Link to={weekLink(placement.teacher.id, placement.date!)} title={s.changes.openWeek}>
        {s.schedule.days[placement.day]} {formatDate(placement.date!)}
      </Link>
      <br />
      {timeOf(schedule, placement)} · {placement.room.name}
    </>
  );
}

export default function ChangesPage() {
  const semesters = useLoad(api.semesters, []);
  const semester = semesters.data?.[0] ?? null;
  const started = semester !== null && semester.start_date !== null;
  // Tipska nedelja se učitava zbog mreže termina, iz koje se računa vreme.
  const loaded = useLoad(
    () =>
      semester === null || !started
        ? Promise.resolve(null)
        : Promise.all([api.schedule(semester.id), api.occurrenceChanges(semester.id)]),
    [semester?.id, started],
  );
  const [filter, setFilter] = useState<ChangeFilter>(NO_FILTER);
  const [error, setError] = useState<string | null>(null);
  const set = (change: Partial<ChangeFilter>) => setFilter((previous) => ({ ...previous, ...change }));

  async function setNoMakeup(change: OccurrenceChange, noMakeup: boolean) {
    setError(null);
    try {
      await api.setNoMakeup(change.id, noMakeup);
      loaded.reload();
    } catch (caught) {
      setError(caught instanceof ApiError && caught.message ? caught.message : s.changes.saveError);
    }
  }

  const heading = <h1>{s.changes.title}</h1>;
  if (semesters.failed || loaded.failed) {
    return (
      <>
        {heading}
        <p className="message error">{s.loadError}</p>
      </>
    );
  }
  if (semesters.data !== null && !started) {
    return (
      <>
        {heading}
        <p className="message">{s.changes.notStarted}</p>
      </>
    );
  }
  if (!loaded.data) {
    return (
      <>
        {heading}
        <p className="message">{s.loading}</p>
      </>
    );
  }

  const [schedule, changes] = loaded.data;
  const options = filterOptions(changes);
  const shown = filterChanges(changes, filter);

  return (
    <>
      {heading}
      <div className="filters">
        <Select
          label={s.changes.teacher}
          value={filter.teacherId}
          options={options.teachers}
          onChange={(teacherId) => set({ teacherId })}
        />
        <Select
          label={s.changes.course}
          value={filter.courseId}
          options={options.courses}
          onChange={(courseId) => set({ courseId })}
        />
        <Select
          label={s.changes.group}
          value={filter.groupId}
          options={options.groups}
          onChange={(groupId) => set({ groupId })}
        />
        <Field label={s.changes.status}>
          <select
            value={filter.status ?? ""}
            onChange={(event) => set({ status: (event.target.value || null) as ChangeStatus | null })}
          >
            <option value="">{s.all}</option>
            {STATUSES.map((status) => (
              <option key={status} value={status}>
                {s.changes.statuses[status]}
              </option>
            ))}
          </select>
        </Field>
      </div>
      {error && <p className="message error">{error}</p>}
      {changes.length === 0 ? (
        <p className="message">{s.changes.empty}</p>
      ) : shown.length === 0 ? (
        <p className="message">{s.noResults}</p>
      ) : (
        <div className={loaded.loading ? "stale" : undefined}>
          <p className="count">{s.shown(shown.length)}</p>
          <table>
            <thead>
              <tr>
                <th>{s.changes.course}</th>
                <th>{s.changes.teacher}</th>
                <th>{s.changes.groups}</th>
                <th>{s.changes.original}</th>
                <th>{s.changes.makeup}</th>
                <th>{s.changes.reason}</th>
                <th>{s.changes.status}</th>
                <th />
              </tr>
            </thead>
            <tbody>
              {shown.map((change) => (
                <tr key={change.id}>
                  <td>
                    {change.original.course.name}
                    <br />
                    <small>{s.allocations.classTypes[change.original.class_type]}</small>
                  </td>
                  <td>
                    {change.original.teacher.first_name} {change.original.teacher.last_name}
                  </td>
                  <td>{change.original.student_groups.map((group) => group.name).join(", ")}</td>
                  <td>
                    <Slot schedule={schedule} placement={change.original} />
                  </td>
                  <td>{change.makeup && <Slot schedule={schedule} placement={change.makeup} />}</td>
                  <td>{change.reason}</td>
                  <td>
                    <span className={`status ${change.status}`}>{s.changes.statuses[change.status]}</span>
                  </td>
                  <td className="row-actions">
                    {change.status === "pending" && (
                      <button type="button" onClick={() => setNoMakeup(change, true)}>
                        {s.changes.setNoMakeup}
                      </button>
                    )}
                    {change.status === "no_makeup" && (
                      <button type="button" onClick={() => setNoMakeup(change, false)}>
                        {s.changes.clearNoMakeup}
                      </button>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </>
  );
}
