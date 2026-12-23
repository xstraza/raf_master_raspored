import { useEffect, useRef, useState } from "react";
import { useSearchParams } from "react-router";

import {
  api,
  ApiError,
  type AvailabilityFinding,
  type AvailabilityOverview,
  type Cell,
  type Semester,
  type TeacherAvailability,
} from "../api";
import {
  inputOf,
  invert,
  MARKED,
  marksOf,
  paintDay,
  paintRect,
  paintSlot,
  stateOf,
  statusOf,
  type CellState,
  type Marks,
} from "../availability";
import { Field, FormDialog, numberOrNull } from "../components";
import { s } from "../strings";
import { clock, slotLabel, slotMinute } from "../time";
import { useLoad } from "../useLoad";
import { semesterLabel } from "./AllocationsPage";

const t = s.availability;
const STATES: CellState[] = ["free", ...MARKED];
const PRIORITIES = [1, 2, 3, 4, 5];
const TEACHER_PARAM = "nastavnik";

function fullName(row: TeacherAvailability): string {
  return `${row.teacher.last_name} ${row.teacher.first_name}`;
}

function slots(grid: AvailabilityOverview): number[] {
  return Array.from({ length: grid.slots_per_day }, (_, slot) => slot);
}

/** Umanjena mreža za pregled: kolone su dani, a redovi slotovi. */
function MiniGrid({ grid, marks }: { grid: AvailabilityOverview; marks: Marks }) {
  return (
    <div className="mini-grid" style={{ gridTemplateColumns: `repeat(${grid.days.length}, 1fr)` }} aria-hidden>
      {slots(grid).map((slot) =>
        grid.days.map((day) => <span key={`${day}:${slot}`} className={`cell-${stateOf(marks, day, slot)}`} />),
      )}
    </div>
  );
}

function Findings({ findings }: { findings: AvailabilityFinding[] }) {
  if (findings.length === 0) return null;
  return (
    <ul className="findings">
      {findings.map((finding) => (
        <li key={finding.message} className={`finding-${finding.level}`}>
          <strong>{t.levels[finding.level]}:</strong> {finding.message}
        </li>
      ))}
    </ul>
  );
}

function Overview({
  semesterId,
  sources,
  data,
  onOpen,
  onCopied,
}: {
  semesterId: number;
  /** Semestri iz kojih može da se preuzme. */
  sources: Semester[];
  data: AvailabilityOverview;
  onOpen: (teacherId: number) => void;
  onCopied: () => void;
}) {
  const [copying, setCopying] = useState(false);
  const [sourceId, setSourceId] = useState(sources[0]?.id ?? 0);
  const [copied, setCopied] = useState<string | null>(null);

  async function copy() {
    const result = await api.copyAvailability(semesterId, sourceId);
    setCopied(t.copy.done(result.copied, result.skipped));
    setCopying(false);
    onCopied();
  }

  if (data.teachers.length === 0) return <p className="message">{t.noTeachers}</p>;
  const statuses = data.teachers.map((row) => statusOf(row.availability));
  const waiting = statuses.filter((status) => status === "unconfirmed").length;
  const done = statuses.filter((status) => status !== "none").length - waiting;
  return (
    <>
      <div className="availability-summary">
        <p className="count">{t.progress(done, data.teachers.length, waiting)}</p>
        {sources.length > 0 && (
          <button type="button" onClick={() => setCopying(true)}>
            {t.copy.action}
          </button>
        )}
        {copied && <p className="message">{copied}</p>}
      </div>
      {copying && (
        <FormDialog title={t.copy.title} onSave={copy} onClose={() => setCopying(false)}>
          <p className="wide">{t.copy.hint}</p>
          <Field label={t.copy.from}>
            <select value={sourceId} onChange={(event) => setSourceId(Number(event.target.value))}>
              {sources.map((semester) => (
                <option key={semester.id} value={semester.id}>
                  {semesterLabel(semester)}
                </option>
              ))}
            </select>
          </Field>
        </FormDialog>
      )}
      <table className="availability-list">
        <thead>
          <tr>
            <th>{t.teacher}</th>
            <th className="number">{t.load}</th>
            <th>{t.grid}</th>
            {MARKED.map((state) => (
              <th key={state} className="number">
                {t.states[state]}
              </th>
            ))}
            <th>{t.status}</th>
            <th>{t.check}</th>
          </tr>
        </thead>
        <tbody>
          {data.teachers.map((row) => (
            <tr key={row.teacher.id}>
              <td>
                <button type="button" className="link" onClick={() => onOpen(row.teacher.id)}>
                  {fullName(row)}
                </button>
              </td>
              <td className="number">{t.hours(row.load_slots)}</td>
              <td>
                <MiniGrid grid={data} marks={marksOf(row.availability)} />
              </td>
              {MARKED.map((state) => (
                <td key={state} className="number">
                  {row.availability[state].length || s.none}
                </td>
              ))}
              <td>
                <span className={`entry-status entry-${statusOf(row.availability)}`}>
                  {t.statuses[statusOf(row.availability)]}
                </span>
              </td>
              <td>
                <Findings findings={row.findings} />
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </>
  );
}

/** Mreža jednog nastavnika. Izmene su lokalne dok se ne sačuvaju. */
function TeacherGrid({
  semesterId,
  sources,
  grid,
  row,
  onSaved,
  onBack,
}: {
  semesterId: number;
  sources: Semester[];
  grid: AvailabilityOverview;
  row: TeacherAvailability;
  onSaved: () => void;
  onBack: () => void;
}) {
  const [marks, setMarks] = useState<Marks>(() => marksOf(row.availability));
  const [tool, setTool] = useState<CellState>("unavailable");
  const [avoidPriority, setAvoidPriority] = useState(row.availability.avoid_priority);
  const [preferPriority, setPreferPriority] = useState(row.availability.prefer_priority);
  const [note, setNote] = useState(row.availability.note);
  const [noRestrictions, setNoRestrictions] = useState(row.availability.no_restrictions);
  // Pravougaonik koji se upravo prevlači, od ćelije na kojoj je počelo do one iznad koje je pokazivač.
  const [drag, setDrag] = useState<{ from: Cell; to: Cell } | null>(null);
  const [dirty, setDirty] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [sourceId, setSourceId] = useState(sources[0]?.id ?? 0);
  const unconfirmed = row.availability.unconfirmed;

  // Posle preuzimanja iz drugog semestra stiže nov unos sa servera i zamenjuje ono što je na ekranu.
  const loaded = useRef(row.availability);
  useEffect(() => {
    if (loaded.current === row.availability || dirty) return;
    loaded.current = row.availability;
    setMarks(marksOf(row.availability));
    setAvoidPriority(row.availability.avoid_priority);
    setPreferPriority(row.availability.prefer_priority);
    setNote(row.availability.note);
    setNoRestrictions(row.availability.no_restrictions);
  }, [row.availability, dirty]);

  async function copyOne() {
    setBusy(true);
    setError(null);
    try {
      await api.copyAvailability(semesterId, sourceId, row.teacher.id);
      setDirty(false);
      onSaved();
    } catch (caught) {
      setError(caught instanceof ApiError && caught.message ? caught.message : s.saveError);
    } finally {
      setBusy(false);
    }
  }

  const shown = drag ? paintRect(marks, grid, drag.from, drag.to, tool) : marks;

  function change(next: Marks) {
    setMarks(next);
    setDirty(true);
  }

  // Prevlačenje se završava gde god da se dugme pusti, i van mreže. Poslednja ćelija se čita iz
  // reference, jer puštanje može da stigne pre nego što se stanje iscrta.
  const latest = useRef({ drag, marks, tool });
  latest.current = { drag, marks, tool };
  const dragging = drag !== null;
  useEffect(() => {
    if (!dragging) return;
    const finish = () => {
      const { drag, marks, tool } = latest.current;
      if (drag) change(paintRect(marks, grid, drag.from, drag.to, tool));
      setDrag(null);
    };
    window.addEventListener("pointerup", finish);
    return () => window.removeEventListener("pointerup", finish);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [dragging]);

  function moveDrag(to: Cell) {
    if (!latest.current.drag) return;
    const next = { from: latest.current.drag.from, to };
    latest.current.drag = next;
    setDrag(next);
  }

  function edited<T>(setter: (value: T) => void) {
    return (value: T) => {
      setter(value);
      setDirty(true);
    };
  }

  async function save() {
    setBusy(true);
    setError(null);
    try {
      await api.setAvailability(
        semesterId,
        row.teacher.id,
        inputOf(marks, {
          avoid_priority: avoidPriority,
          prefer_priority: preferPriority,
          note,
          no_restrictions: noRestrictions,
        }),
      );
      setDirty(false);
      onSaved();
    } catch (caught) {
      setError(caught instanceof ApiError && caught.message ? caught.message : s.saveError);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="availability">
      <div className="heading">
        <h2>{fullName(row)}</h2>
        <button type="button" onClick={onBack}>
          {dirty ? t.discard : t.back}
        </button>
      </div>
      <div className="availability-body">
        <div>
          <div className="availability-tools">
            <div className="segmented" role="group" aria-label={t.tool}>
              {STATES.map((state) => (
                <button
                  key={state}
                  type="button"
                  className={tool === state ? "primary" : undefined}
                  aria-pressed={tool === state}
                  onClick={() => setTool(state)}
                >
                  <span className={`swatch cell-${state}`} />
                  {t.states[state]}
                </button>
              ))}
            </div>
            <button type="button" onClick={() => change(invert(marks, grid))}>
              {t.invert}
            </button>
            <button type="button" onClick={() => change(new Map())} disabled={marks.size === 0}>
              {t.clear}
            </button>
          </div>
          <p className="message">{t.hint}</p>
          <table className="availability-grid">
            <thead>
              <tr>
                <td />
                {grid.days.map((day) => (
                  <th key={day}>
                    <button type="button" title={t.wholeDay} onClick={() => change(paintDay(marks, grid, day, tool))}>
                      {s.schedule.days[day]}
                    </button>
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {slots(grid).map((slot) => (
                <tr key={slot}>
                  <th>
                    <button
                      type="button"
                      title={t.wholeSlotAt(clock(slotMinute(grid, slot)), clock(slotMinute(grid, slot + 1)))}
                      onClick={() => change(paintSlot(marks, grid, slot, tool))}
                    >
                      {slotLabel(grid, slot)}
                    </button>
                  </th>
                  {grid.days.map((day) => {
                    const state = stateOf(shown, day, slot);
                    return (
                      <td key={day}>
                        <button
                          type="button"
                          className={`cell cell-${state}`}
                          aria-label={`${s.schedule.days[day]} ${clock(slotMinute(grid, slot))}: ${t.states[state]}`}
                          onPointerDown={(event) => {
                            event.preventDefault();
                            const start = { from: [day, slot] as Cell, to: [day, slot] as Cell };
                            latest.current.drag = start;
                            setDrag(start);
                          }}
                          onPointerEnter={() => moveDrag([day, slot])}
                          onKeyDown={(event) => {
                            if (event.key !== "Enter" && event.key !== " ") return;
                            event.preventDefault();
                            change(paintRect(marks, grid, [day, slot], [day, slot], tool));
                          }}
                        >
                          {t.glyphs[state]}
                        </button>
                      </td>
                    );
                  })}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <div className="availability-side">
          {unconfirmed && <p className="message warning">{t.copy.unconfirmed}</p>}
          <Findings findings={row.findings} />
          {dirty && row.findings.length > 0 && <p className="message">{t.staleFindings}</p>}
          <Field label={t.avoidPriority}>
            <select value={avoidPriority} onChange={(event) => edited(setAvoidPriority)(Number(event.target.value))}>
              {PRIORITIES.map((priority) => (
                <option key={priority} value={priority}>
                  {t.priority(priority)}
                </option>
              ))}
            </select>
          </Field>
          <Field label={t.preferPriority}>
            <select value={preferPriority} onChange={(event) => edited(setPreferPriority)(Number(event.target.value))}>
              {PRIORITIES.map((priority) => (
                <option key={priority} value={priority}>
                  {t.priority(priority)}
                </option>
              ))}
            </select>
          </Field>
          <Field label={t.note}>
            <textarea
              rows={5}
              maxLength={2000}
              placeholder={t.notePlaceholder}
              value={note}
              onChange={(event) => edited(setNote)(event.target.value)}
            />
          </Field>
          <label className="check" title={t.noRestrictionsHint}>
            <input
              type="checkbox"
              disabled={marks.size > 0}
              checked={noRestrictions && marks.size === 0}
              onChange={(event) => edited(setNoRestrictions)(event.target.checked)}
            />
            {t.noRestrictions}
          </label>
          <div className="availability-save">
            <button type="button" className="primary" onClick={save} disabled={busy || (!dirty && !unconfirmed)}>
              {unconfirmed && !dirty ? t.copy.confirm : s.save}
            </button>
            <span className="message">{dirty ? t.unsaved : unconfirmed ? t.copy.waiting : t.saved}</span>
          </div>
          {error && <p className="message error">{error}</p>}
          {sources.length > 0 && (
            <div className="availability-copy">
              <Field label={t.copy.one}>
                <select value={sourceId} onChange={(event) => setSourceId(Number(event.target.value))}>
                  {sources.map((semester) => (
                    <option key={semester.id} value={semester.id}>
                      {semesterLabel(semester)}
                    </option>
                  ))}
                </select>
              </Field>
              <button type="button" onClick={copyOne} disabled={busy}>
                {row.availability.entered ? t.copy.oneReplace : t.copy.oneAction}
              </button>
            </div>
          )}
          <h3>{t.classes(row.load_slots)}</h3>
          <ul className="availability-classes">
            {row.classes.map((item) => (
              <li key={item.id}>
                {item.course} · {s.allocations.classTypes[item.class_type]} · {t.hours(item.duration_slots)}
              </li>
            ))}
          </ul>
        </div>
      </div>
    </div>
  );
}

export default function AvailabilityPage() {
  const semesters = useLoad(api.semesters, []);
  const [semesterId, setSemesterId] = useState<number | null>(null);
  const [params, setParams] = useSearchParams();
  const teacherId = numberOrNull(params.get(TEACHER_PARAM) ?? "");

  useEffect(() => {
    if (semesterId === null && semesters.data && semesters.data.length > 0) setSemesterId(semesters.data[0].id);
  }, [semesters.data, semesterId]);

  const overview = useLoad(
    () => (semesterId === null ? Promise.resolve(null) : api.availability(semesterId)),
    [semesterId],
  );
  const selected = overview.data?.teachers.find((row) => row.teacher.id === teacherId) ?? null;

  const sources = (semesters.data ?? []).filter((semester) => semester.id !== semesterId);

  function open(id: number | null) {
    setParams(id === null ? {} : { [TEACHER_PARAM]: String(id) });
  }

  if (semesters.data && semesters.data.length === 0) {
    return (
      <>
        <h1>{t.title}</h1>
        <p className="message">{s.allocations.noSemesters}</p>
      </>
    );
  }

  return (
    <>
      <h1>{t.title}</h1>
      <div className="filters">
        <Field label={s.allocations.semester}>
          <select
            value={semesterId ?? ""}
            disabled={selected !== null}
            onChange={(event) => setSemesterId(numberOrNull(event.target.value))}
          >
            {(semesters.data ?? []).map((semester) => (
              <option key={semester.id} value={semester.id}>
                {semesterLabel(semester)}
              </option>
            ))}
          </select>
        </Field>
      </div>
      {overview.failed && <p className="message error">{s.loadError}</p>}
      {!overview.failed && overview.data === null && <p className="message">{s.loading}</p>}
      {overview.data && semesterId !== null && selected && (
        <TeacherGrid
          key={selected.teacher.id}
          semesterId={semesterId}
          sources={sources}
          grid={overview.data}
          row={selected}
          onSaved={overview.reload}
          onBack={() => open(null)}
        />
      )}
      {overview.data && semesterId !== null && !selected && (
        <Overview
          key={semesterId}
          semesterId={semesterId}
          sources={sources}
          data={overview.data}
          onOpen={open}
          onCopied={overview.reload}
        />
      )}
    </>
  );
}
