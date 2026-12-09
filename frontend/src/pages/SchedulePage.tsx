import type { CSSProperties } from "react";
import { Link, useSearchParams } from "react-router";

import { api, type Placement, type Schedule } from "../api";
import { Field } from "../components";
import { s } from "../strings";
import { useLoad } from "../useLoad";
import { semesterLabel } from "./AllocationsPage";

const MODES = ["grupa", "nastavnik", "ucionica"] as const;
type Mode = (typeof MODES)[number];
type Option = { id: number; label: string };

function teacherName(placement: Placement): string {
  return `${placement.teacher.first_name} ${placement.teacher.last_name}`;
}

/** Ono po čemu se raspored gleda: grupe, nastavnici ili učionice jednog časa. */
function subjects(placement: Placement, mode: Mode): Option[] {
  if (mode === "grupa") return placement.student_groups.map((group) => ({ id: group.id, label: group.name }));
  if (mode === "nastavnik") {
    const { id, first_name, last_name } = placement.teacher;
    return [{ id, label: `${last_name} ${first_name}` }];
  }
  return [{ id: placement.room.id, label: placement.room.name }];
}

/** Sve što se javlja u rasporedu, za padajuću listu. "Raf 2" je pre "Raf 10". */
function options(placements: Placement[], mode: Mode): Option[] {
  const found = new Map<number, string>();
  for (const placement of placements) {
    for (const option of subjects(placement, mode)) found.set(option.id, option.label);
  }
  return [...found]
    .map(([id, label]) => ({ id, label }))
    .sort((a, b) => a.label.localeCompare(b.label, "sr-Latn", { numeric: true }));
}

type Positioned = { placement: Placement; lane: number; lanes: number };

/**
 * Raspoređuje časove jednog dana. Časovi koji se preklapaju stoje jedan pored
 * drugog, a čas koji se ni sa čim ne preklapa zauzima celu širinu dana.
 */
function layout(placements: Placement[]): Positioned[] {
  const sorted = [...placements].sort(
    (a, b) => a.start_slot - b.start_slot || b.duration_slots - a.duration_slots,
  );
  const result: Positioned[] = [];
  let overlapping: Positioned[] = [];
  let laneEnds: number[] = [];
  let end = 0;

  function close() {
    for (const item of overlapping) item.lanes = laneEnds.length;
    result.push(...overlapping);
    overlapping = [];
    laneEnds = [];
  }

  for (const placement of sorted) {
    if (placement.start_slot >= end) close();
    let lane = laneEnds.findIndex((laneEnd) => laneEnd <= placement.start_slot);
    if (lane === -1) lane = laneEnds.length;
    laneEnds[lane] = placement.start_slot + placement.duration_slots;
    end = Math.max(end, laneEnds[lane]);
    overlapping.push({ placement, lane, lanes: 1 });
  }
  close();
  return result;
}

function clock(minutes: number): string {
  const pad = (value: number) => String(value).padStart(2, "0");
  return `${pad(Math.floor(minutes / 60))}:${pad(minutes % 60)}`;
}

/** Čas počinje kad i njegov prvi slot, a završava se na pun sat. */
function times(schedule: Schedule) {
  const [hours, minutes] = schedule.first_slot_start.split(":").map(Number);
  const start = (slot: number) => hours * 60 + minutes + slot * schedule.slot_minutes;
  return {
    slotStart: (slot: number) => clock(start(slot)),
    range: (placement: Placement) => {
      const end = start(placement.start_slot + placement.duration_slots);
      return `${clock(start(placement.start_slot))}–${clock(end - (end % 60))}`;
    },
  };
}

function Block({
  item,
  mode,
  selectedId,
  time,
}: {
  item: Positioned;
  mode: Mode;
  selectedId: number;
  time: string;
}) {
  const { placement, lane, lanes } = item;
  const link = (to: Mode, id: number) => `?po=${to}&id=${id}`;
  return (
    <article
      className={`block ${placement.class_type}`}
      style={
        {
          "--start": placement.start_slot,
          "--duration": placement.duration_slots,
          left: `${(lane / lanes) * 100}%`,
          width: `${100 / lanes}%`,
        } as CSSProperties
      }
    >
      <strong>{placement.course.name}</strong>
      <span className="block-kind">
        {s.allocations.classTypes[placement.class_type]} · {time}
      </span>
      {mode !== "nastavnik" && <Link to={link("nastavnik", placement.teacher.id)}>{teacherName(placement)}</Link>}
      {mode !== "ucionica" && <Link to={link("ucionica", placement.room.id)}>{placement.room.name}</Link>}
      <span className="block-groups">
        {placement.student_groups.map((group) =>
          mode === "grupa" && group.id === selectedId ? (
            <span key={group.id}>{group.name}</span>
          ) : (
            <Link key={group.id} to={link("grupa", group.id)}>
              {group.name}
            </Link>
          ),
        )}
      </span>
    </article>
  );
}

function Grid({ schedule, shown, mode, selectedId }: { schedule: Schedule; shown: Placement[]; mode: Mode; selectedId: number }) {
  const slots = Array.from({ length: schedule.slots_per_day }, (_, slot) => slot);
  const { slotStart, range } = times(schedule);
  return (
    <div className="schedule" style={{ gridTemplateColumns: `3.5rem repeat(${schedule.days.length}, minmax(0, 1fr))` }}>
      <div />
      {schedule.days.map((day) => (
        <div key={day} className="schedule-day">
          {s.schedule.days[day]}
        </div>
      ))}
      <div className="schedule-times">
        {slots.map((slot) => (
          <div key={slot}>{slotStart(slot)}</div>
        ))}
      </div>
      {schedule.days.map((day) => (
        <div key={day} className="schedule-column" style={{ height: `calc(${slots.length} * var(--slot))` }}>
          {layout(shown.filter((placement) => placement.day === day)).map((item) => (
            <Block key={item.placement.id} item={item} mode={mode} selectedId={selectedId} time={range(item.placement)} />
          ))}
        </div>
      ))}
    </div>
  );
}

export default function SchedulePage() {
  const semesters = useLoad(api.semesters, []);
  // Najnoviji semestar je prvi u spisku.
  const semester = semesters.data?.[0] ?? null;
  const schedule = useLoad(
    () => (semester === null ? Promise.resolve(null) : api.schedule(semester.id)),
    [semester?.id],
  );
  const [params, setParams] = useSearchParams();

  if (semesters.failed || schedule.failed) {
    return (
      <>
        <h1>{s.schedule.title}</h1>
        <p className="message error">{s.loadError}</p>
      </>
    );
  }
  if (semesters.data?.length === 0 || (schedule.data && schedule.data.version === null)) {
    return (
      <>
        <h1>{s.schedule.title}</h1>
        <p className="message">{s.schedule.noSchedule}</p>
      </>
    );
  }
  if (!semester || !schedule.data?.version) {
    return (
      <>
        <h1>{s.schedule.title}</h1>
        <p className="message">{s.loading}</p>
      </>
    );
  }

  const mode = MODES.find((candidate) => candidate === params.get("po")) ?? "grupa";
  const choices = options(schedule.data.placements, mode);
  const requested = Number(params.get("id"));
  const selectedId = choices.some((choice) => choice.id === requested) ? requested : (choices[0]?.id ?? 0);
  const shown = schedule.data.placements.filter((placement) =>
    subjects(placement, mode).some((option) => option.id === selectedId),
  );

  return (
    <>
      <h1>{s.schedule.title}</h1>
      <div className="filters">
        <Field label={s.schedule.viewBy}>
          <div className="segmented">
            {MODES.map((candidate) => (
              <button
                key={candidate}
                type="button"
                className={candidate === mode ? "primary" : undefined}
                onClick={() => setParams({ po: candidate })}
              >
                {s.schedule.modes[candidate]}
              </button>
            ))}
          </div>
        </Field>
        <Field label={s.schedule.modes[mode]}>
          <select value={selectedId} onChange={(event) => setParams({ po: mode, id: event.target.value })}>
            {choices.map((choice) => (
              <option key={choice.id} value={choice.id}>
                {choice.label}
              </option>
            ))}
          </select>
        </Field>
      </div>
      <p className="count">{s.schedule.summary(schedule.data.version.name, semesterLabel(semester), shown.length)}</p>
      <Grid schedule={schedule.data} shown={shown} mode={mode} selectedId={selectedId} />
    </>
  );
}
