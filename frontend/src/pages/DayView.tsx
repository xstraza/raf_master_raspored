import type { CSSProperties } from "react";
import { Link } from "react-router";

import type { Placement, Room, Schedule } from "../api";
import { colorKey, colorStyle } from "../colors";
import { buildings, hour } from "../day";
import { s } from "../strings";
import { clock, slotMinute } from "../time";
import { matches, type Filter } from "../week";

const link = (view: "grupa" | "nastavnik" | "ucionica", id: number) => `?po=${view}&id=${id}`;

function roomDetails(room: Room): string {
  return [room.room_type, room.capacity && s.schedule.seats(room.capacity)].filter(Boolean).join(" · ");
}

function hourRange(schedule: Schedule, start: number, end: number): string {
  return `${clock(slotMinute(schedule, start))}–${clock(slotMinute(schedule, end))}`;
}

/** Kartice zbirnog prikaza: nedelja i dani. */
export function DayTabs({
  schedule,
  day,
  onSelect,
}: {
  schedule: Schedule;
  day: number | null;
  onSelect: (day: number | null) => void;
}) {
  return (
    <div className="segmented day-tabs" role="tablist">
      <button type="button" role="tab" aria-selected={day === null} className={day === null ? "primary" : undefined} onClick={() => onSelect(null)}>
        {s.schedule.day.week}
      </button>
      {schedule.days.map((candidate) => (
        <button
          key={candidate}
          type="button"
          role="tab"
          aria-selected={day === candidate}
          className={day === candidate ? "primary" : undefined}
          onClick={() => onSelect(candidate)}
        >
          {s.schedule.days[candidate]}
        </button>
      ))}
    </div>
  );
}

/** Čas kao traka u redu svoje učionice. Pod mišem pokazuje sve podatke i veze. */
function Bar({ placement, schedule, faded }: { placement: Placement; schedule: Schedule; faded: boolean }) {
  const color = colorStyle(colorKey(placement));
  const groups = placement.student_groups.map((group) => group.name).join(", ");
  return (
    <article
      className={`bar ${placement.class_type} ${color.className}${faded ? " faded" : ""}`}
      style={{ ...color.style, gridColumn: `${placement.start_slot + 1} / span ${placement.duration_slots}` }}
    >
      <span className="bar-text">
        <strong>{placement.course.name}</strong>
        <span>
          {groups} · {placement.teacher.last_name}
        </span>
      </span>
      <span className="bar-details">
        <strong>{placement.course.name}</strong>
        <span className="block-kind">
          {s.allocations.classTypes[placement.class_type]} ·{" "}
          {hourRange(schedule, placement.start_slot, placement.start_slot + placement.duration_slots)}
        </span>
        <Link to={link("nastavnik", placement.teacher.id)}>
          {placement.teacher.first_name} {placement.teacher.last_name}
        </Link>
        <Link to={link("ucionica", placement.room.id)}>{placement.room.name}</Link>
        <span className="block-groups">
          {placement.student_groups.map((group) => (
            <Link key={group.id} to={link("grupa", group.id)}>
              {group.name}
            </Link>
          ))}
        </span>
      </span>
    </article>
  );
}

/** Mreža jednog dana: učionice su redovi po zgradama, sati kolone. */
export function DayGrid({
  schedule,
  placements,
  rooms,
  day,
  slot,
  filter,
  onSelectSlot,
}: {
  schedule: Schedule;
  placements: Placement[];
  rooms: Room[];
  day: number;
  slot: number | null;
  filter: Filter;
  onSelectSlot: (slot: number | null) => void;
}) {
  const slots = Array.from({ length: schedule.slots_per_day }, (_, index) => index);
  const today = placements.filter((placement) => placement.day === day);
  const highlight = slot !== null && <div className="day-highlight" style={{ "--slot-index": slot } as CSSProperties} />;
  return (
    <div className="day-grid" style={{ "--slots": schedule.slots_per_day } as CSSProperties}>
      <div className="day-head">
        <div />
        <div className="day-hours">
          {slots.map((candidate) => (
            <button
              key={candidate}
              type="button"
              aria-pressed={candidate === slot}
              title={s.schedule.day.showHour}
              onClick={() => onSelectSlot(candidate === slot ? null : candidate)}
            >
              {clock(slotMinute(schedule, candidate))}
            </button>
          ))}
        </div>
      </div>
      {buildings(rooms).map((building) => (
        <section key={building.name ?? ""} className="day-building">
          <h2>{building.name ?? s.schedule.day.otherRooms}</h2>
          {building.rooms.map((room) => (
            <div key={room.id} className="day-row">
              <div className="day-room">
                <Link to={link("ucionica", room.id)}>{room.name}</Link>
                <small>{roomDetails(room)}</small>
              </div>
              <div className="day-track">
                {highlight}
                {today
                  .filter((placement) => placement.room.id === room.id)
                  .sort((a, b) => a.start_slot - b.start_slot)
                  .map((placement) => (
                    <Bar key={placement.id} placement={placement} schedule={schedule} faded={!matches(placement, filter)} />
                  ))}
              </div>
            </div>
          ))}
        </section>
      ))}
    </div>
  );
}

function HourItem({ placement }: { placement: Placement }) {
  const color = colorStyle(colorKey(placement));
  return (
    <li>
      <span className={`swatch ${color.className}`} style={color.style} />
      <span>
        <strong>{placement.course.name}</strong> · {s.allocations.classTypes[placement.class_type]}
        <br />
        <Link to={link("ucionica", placement.room.id)}>{placement.room.name}</Link> ·{" "}
        <Link to={link("nastavnik", placement.teacher.id)}>
          {placement.teacher.first_name} {placement.teacher.last_name}
        </Link>{" "}
        ·{" "}
        {placement.student_groups.map((group, index) => (
          <span key={group.id}>
            {index > 0 && ", "}
            <Link to={link("grupa", group.id)}>{group.name}</Link>
          </span>
        ))}
      </span>
    </li>
  );
}

/** Sve što se dešava u jednom satu: časovi, slobodne učionice, koliko je ljudi zauzeto. */
export function HourPanel({
  schedule,
  placements,
  rooms,
  day,
  slot,
  filter,
  onClose,
}: {
  schedule: Schedule;
  placements: Placement[];
  rooms: Room[];
  day: number;
  slot: number;
  filter: Filter;
  onClose: () => void;
}) {
  const { shown, others, free, teachers, groups } = hour(placements, rooms, day, slot, filter);
  return (
    <aside className="hour-panel" aria-label={s.schedule.day.panel}>
      <div className="hour-panel-head">
        <h2>
          {s.schedule.days[day]} {hourRange(schedule, slot, slot + 1)}
        </h2>
        <button type="button" onClick={onClose} aria-label={s.schedule.day.close}>
          ×
        </button>
      </div>
      <p className="count">{s.schedule.day.stats(shown.length + others.length, teachers, groups)}</p>
      {shown.length === 0 && others.length === 0 && <p className="message">{s.schedule.day.noClasses}</p>}
      <ul className="hour-list">
        {shown.map((placement) => (
          <HourItem key={placement.id} placement={placement} />
        ))}
      </ul>
      {others.length > 0 && (
        <details>
          <summary>{s.schedule.day.others(others.length)}</summary>
          <ul className="hour-list">
            {others.map((placement) => (
              <HourItem key={placement.id} placement={placement} />
            ))}
          </ul>
        </details>
      )}
      <h3>{s.schedule.day.freeRooms(free.length)}</h3>
      <ul className="hour-free">
        {free.map((room) => (
          <li key={room.id}>
            <Link to={link("ucionica", room.id)}>{room.name}</Link>
            <small>{roomDetails(room)}</small>
          </li>
        ))}
      </ul>
    </aside>
  );
}
