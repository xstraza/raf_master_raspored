import type { CSSProperties } from "react";

import type { Placement, Room, Schedule } from "../api";
import { hasYears, programColor, programsIn, YEARS } from "../colors";
import { closedLabel, dayName, isClosed } from "../dayName";
import { s } from "../strings";
import { intensity, isFiltered, pressure, segments, totals, weekCells, type Cell, type Filter } from "../week";
import { clock, slotLabel, slotMinute } from "../time";

/** Izbor programa i godina. Ništa izabrano znači sve. */
export function FilterChips({
  placements,
  filter,
  onChange,
}: {
  placements: Placement[];
  filter: Filter;
  onChange: (filter: Filter) => void;
}) {
  const toggle = <T,>(values: T[], value: T) =>
    values.includes(value) ? values.filter((other) => other !== value) : [...values, value];
  const programs = programsIn(placements);
  return (
    <div className="filter-chips">
      <div role="group" aria-label={s.schedule.week.programs}>
        <span>{s.schedule.week.programs}</span>
        {programs.map((program) => (
          <button
            key={program}
            type="button"
            className="chip"
            aria-pressed={filter.programs.includes(program)}
            onClick={() => onChange({ ...filter, programs: toggle(filter.programs, program) })}
          >
            {program}
          </button>
        ))}
      </div>
      <div role="group" aria-label={s.schedule.week.years}>
        <span>{s.schedule.week.years}</span>
        {YEARS.map((year) => (
          <button
            key={year}
            type="button"
            className="chip"
            aria-pressed={filter.years.includes(year)}
            onClick={() => onChange({ ...filter, years: toggle(filter.years, year) })}
          >
            {year}
          </button>
        ))}
      </div>
      {isFiltered(filter) && (
        <button type="button" className="chip-reset" onClick={() => onChange({ programs: [], years: [] })}>
          {s.schedule.week.clearFilter}
        </button>
      )}
      {filter.years.length > 0 && programs.some((program) => !hasYears(program)) && (
        <span className="filter-note">{s.schedule.week.noYearNote}</span>
      )}
    </div>
  );
}

function Strip({ cell }: { cell: Cell }) {
  return (
    <span className="week-strip">
      {segments(cell.shown).map(({ program, count }) => (
        <span
          key={program ?? ""}
          className={`week-segment${program === null ? " mixed" : ""}`}
          style={{ flexGrow: count, background: program === null ? undefined : programColor(program) }}
        />
      ))}
    </span>
  );
}

/** Nedeljni pregled: za svaki dan i sat koliko je zgrada puna i ko tada ima nastavu. */
export function WeekView({
  schedule,
  placements,
  rooms,
  filter,
  onSelect,
}: {
  schedule: Schedule;
  placements: Placement[];
  rooms: Room[];
  filter: Filter;
  /** Otvara dan sa spiskom tog sata. */
  onSelect: (day: number, slot: number) => void;
}) {
  const cells = weekCells(placements, schedule.days, schedule.slots_per_day, rooms, filter, schedule.events);
  const { byDay, bySlot } = totals(cells);
  const filtered = isFiltered(filter);
  const start = (slot: number) => slotMinute(schedule, slot);

  return (
    <div
      className="week"
      style={{ gridTemplateColumns: `6.5rem repeat(${schedule.slots_per_day}, minmax(2.75rem, 1fr)) 3.5rem` }}
    >
      <div className="week-corner" />
      {bySlot.map((_, slot) => (
        <div key={slot} className="week-hour">
          {slotLabel(schedule, slot)}
        </div>
      ))}
      <div className="week-hour">{s.schedule.week.total}</div>

      {cells.map((row, index) => (
        <div key={row[0]?.day ?? index} className="week-row">
          <div
            className={`week-day${isClosed(schedule, schedule.days[index]) ? " closed" : ""}`}
            title={closedLabel(schedule, schedule.days[index]) ?? undefined}
          >
            {dayName(schedule, schedule.days[index])}
          </div>
          {row.map((cell) => {
            const level = pressure(cell);
            const label = s.schedule.week.cellTitle(
              dayName(schedule, cell.day),
              `${clock(start(cell.slot))}–${clock(start(cell.slot + 1))}`,
              cell.occupied,
              cell.total,
              cell.shown.length,
              filtered,
            );
            return (
              <button
                key={cell.slot}
                type="button"
                className={`week-cell${level ? ` ${level}` : ""}`}
                style={{ "--fill": intensity(cell, cells, filter) } as CSSProperties}
                title={label}
                aria-label={label}
                onClick={() => onSelect(cell.day, cell.slot)}
              >
                <span className="week-count">
                  {filtered ? cell.shown.length || "" : cell.occupied > 0 ? `${cell.occupied}/${cell.total}` : ""}
                </span>
                <Strip cell={cell} />
              </button>
            );
          })}
          <div className="week-total">{byDay[index]}</div>
        </div>
      ))}

      <div className="week-corner week-foot">{s.schedule.week.total}</div>
      {bySlot.map((count, slot) => (
        <div key={slot} className="week-total">
          {count}
        </div>
      ))}
      <div className="week-total" />
    </div>
  );
}
