import { useCallback, useEffect, useMemo, useRef, useState, type CSSProperties, type PointerEvent as ReactPointerEvent } from "react";
import { Link, useSearchParams } from "react-router";

import { api, ApiError, type Event, type Placement, type Room, type Schedule } from "../api";
import { landing, MARKED, marksOf, stateOf, windowScore, type Marks } from "../availability";
import { colorKey, colorStyle, hasYears, hue, programsIn, YEARS } from "../colors";
import { addDays, formatDay, mondayOf } from "../dates";
import { buildings } from "../day";
import { trackDrag } from "../drag";
import {
  draftOf,
  EVENT_PARAM,
  eventDrop,
  firstFree,
  freeRange,
  inputOf,
  NEW_EVENT_ID,
  occupancyOf,
  paintSpan,
  resizeSpan,
  takenSlots,
  withDraft,
  type Edge,
  weekEventsLink,
  type EventDraft,
} from "../events";
import {
  blocker,
  busySlots,
  conflictsOf,
  dropAt,
  isUnplaced,
  unplacedAsPlacement,
  waiting,
  type Drop,
  type Target,
} from "../scheduleRules";
import { Combobox, Field, FormDialog } from "../components";
import { s } from "../strings";
import { clock, slotLabel, slotMinute } from "../time";
import { useLoad } from "../useLoad";
import { matches, readFilter, writeFilter } from "../week";
import { semesterLabel } from "./AllocationsPage";
import { DayGrid, DayTabs, EventHandles, HourPanel, type DragDays, type MoveEvent, type MoveInRoom } from "./DayView";
import { closedLabel, dayName, isClosed, isOutside } from "../dayName";
import { EVENT_ANCHOR, EventPopover, eventTime } from "./Events";
import { CancelDialog, PendingList, PermanentList, ScopeDialog, type ScopeChoice } from "./Pending";
import { SemesterBar } from "./SemesterBar";
import { selectedVersion, VERSION_PARAM, versionLabel } from "../versions";
import { VersionActions } from "./VersionActions";
import { UnplacedList } from "./UnplacedList";
import { VersionScore } from "./VersionScore";
import { selectedWeek, useScheduleLink, WEEK_PARAM, WeekPicker } from "./WeekPicker";
import { FilterChips, WeekView } from "./WeekView";

const MODES = ["grupa", "nastavnik", "ucionica"] as const;
type Mode = (typeof MODES)[number];
/** Prikaz po jednoj grupi, nastavniku ili učionici, ili zbirni prikaz svega. */
const VIEWS = [...MODES, "sve"] as const;
type View = (typeof VIEWS)[number];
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

/** Učionice za padajuću listu, iz časova i događaja. */
function roomOptions(used: Pick<Placement, "room">[]): Option[] {
  const found = new Map(used.map(({ room }) => [room.id, room.name]));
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

/** Čas počinje kad i njegov prvi slot, a završava se na pun sat. */
function times(schedule: Schedule) {
  const start = (slot: number) => slotMinute(schedule, slot);
  return {
    slotStart: (slot: number) => slotLabel(schedule, slot),
    range: (placement: Placement) => {
      const end = start(placement.start_slot + placement.duration_slots);
      return `${clock(start(placement.start_slot))}–${clock(end - (end % 60))}`;
    },
  };
}

function roomLabel(room: Room): string {
  return [room.name, room.room_type, room.capacity && s.schedule.seats(room.capacity)].filter(Boolean).join(" · ");
}

type Drag = {
  placement: Placement;
  /** Časovi u sukobu koji nisu u ovom prikazu. Dok se čas drži, prikazuju se sivo. */
  hidden: Placement[];
  busy: Map<number, Set<number>>;
  target: Target | null;
};

function Block({
  item,
  mode,
  selectedId,
  time,
  dragged,
  ghost = false,
  unavailable = false,
  onGrab,
  onCancel,
  onLock,
}: {
  item: Positioned;
  mode: Mode;
  selectedId: number;
  time: string;
  dragged: boolean;
  /** Čas iz drugog prikaza koji zauzima termin. */
  ghost?: boolean;
  /** Čas je u terminu u kom njegov nastavnik ne može. */
  unavailable?: boolean;
  onGrab?: (event: ReactPointerEvent<HTMLElement>, placement: Placement) => void;
  /** Bez ovoga termin ne može da se otkaže. */
  onCancel?: (placement: Placement) => void;
  /** Bez ovoga smeštaj ne može da se zaključa ni otključa. */
  onLock?: (placement: Placement) => void;
}) {
  const { placement, lane, lanes } = item;
  const link = useScheduleLink();
  const color = colorStyle(colorKey(placement));
  // Zaključan čas se ne prevlači dok se ne otključa.
  const grabbable = onGrab && !ghost && !placement.locked;
  const lockLabel = placement.locked ? s.schedule.lock.unlock : s.schedule.lock.lock;
  return (
    <article
      className={`block ${placement.class_type} ${ghost ? "ghost" : color.className}${grabbable ? " movable" : ""}${placement.locked && !ghost ? " locked" : ""}${dragged ? " dragged" : ""}${placement.change_id !== null ? " makeup" : ""}${unavailable && !ghost ? " unavailable" : ""}`}
      style={
        {
          ...(ghost ? {} : color.style),
          "--start": placement.start_slot,
          "--duration": placement.duration_slots,
          left: `${(lane / lanes) * 100}%`,
          width: `${100 / lanes}%`,
        } as CSSProperties
      }
      onPointerDown={grabbable ? (event) => onGrab(event, placement) : undefined}
    >
      {onLock && !ghost && (
        <button
          type="button"
          className="block-lock"
          title={lockLabel}
          aria-label={lockLabel}
          aria-pressed={placement.locked}
          // Dugme nije deo prevlačenja časa.
          onPointerDown={(event) => event.stopPropagation()}
          onClick={() => onLock(placement)}
        >
          {placement.locked ? s.schedule.lock.lockedMark : s.schedule.lock.unlockedMark}
        </button>
      )}
      {!onLock && placement.locked && !ghost && (
        <span className="block-lock shown" title={s.schedule.lock.locked}>
          {s.schedule.lock.lockedMark}
        </span>
      )}
      {onCancel && !ghost && (
        <button
          type="button"
          className="block-cancel"
          title={placement.change_id !== null ? s.schedule.makeup.remove : s.schedule.cancel.action}
          aria-label={placement.change_id !== null ? s.schedule.makeup.remove : s.schedule.cancel.action}
          // Dugme nije deo prevlačenja časa.
          onPointerDown={(event) => event.stopPropagation()}
          onClick={() => onCancel(placement)}
        >
          ×
        </button>
      )}
      <strong>{placement.course.name}</strong>
      {unavailable && !ghost && <em className="block-error">{s.schedule.availability.unavailable}</em>}
      {placement.original_date && <em>{s.schedule.makeup.label(formatDay(placement.original_date))}</em>}
      <span className="block-kind">
        {s.allocations.classTypes[placement.class_type]} · {time}
      </span>
      {mode !== "nastavnik" && (
        <Link to={link("nastavnik", placement.teacher.id)} draggable={false}>
          {teacherName(placement)}
        </Link>
      )}
      {mode !== "ucionica" && (
        <Link to={link("ucionica", placement.room.id)} draggable={false}>
          {placement.room.name}
        </Link>
      )}
      <span className="block-groups">
        {placement.student_groups.map((group) =>
          mode === "grupa" && group.id === selectedId ? (
            <span key={group.id}>{group.name}</span>
          ) : (
            <Link key={group.id} to={link("grupa", group.id)} draggable={false}>
              {group.name}
            </Link>
          ),
        )}
      </span>
    </article>
  );
}

/** Šta boje znače: nijansa je program, svetlina godina, debela ivica predavanja. */
function Legend({ placements }: { placements: Placement[] }) {
  const swatch = (program: string, year: number | null) => colorStyle({ kind: "program", program, year }).style;
  return (
    <div className="legend" aria-label={s.schedule.legend.title}>
      {programsIn(placements).map((program) => (
        <span key={program} className="legend-item">
          <strong style={{ color: `hsl(${hue(program)} 55% 32%)` }}>{program}</strong>
          {hasYears(program) ? (
            YEARS.map((year) => (
              <span key={year} className="swatch" style={swatch(program, year)} title={s.schedule.legend.year(year)}>
                {year}
              </span>
            ))
          ) : (
            <span className="swatch" style={swatch(program, null)} />
          )}
        </span>
      ))}
      <span className="legend-item">
        <span className="swatch mixed" />
        {s.schedule.legend.mixed}
      </span>
      <span className="legend-item">
        <span className="swatch lecture" />
        {s.schedule.legend.lecture}
      </span>
      <span className="legend-item">
        <span className="swatch exercise" />
        {s.schedule.legend.exercise}
      </span>
    </div>
  );
}

function Grid({
  schedule,
  placements,
  rooms,
  blockers = [],
  tray = [],
  shown,
  events = [],
  activeEventId = null,
  onEventClick,
  onCancel,
  onLock,
  mode,
  selectedId,
  windows,
  onMove,
  onEventMove,
  onPaint,
}: {
  schedule: Schedule;
  /** Svi časovi verzije, jer zauzetost zavisi i od onih koji se ne prikazuju. */
  placements: Placement[];
  /** Sve učionice, za izbor druge kad je dosadašnja zauzeta. */
  rooms: Room[];
  /** Ono što zauzima učionice a nije čas: događaji. */
  blockers?: Placement[];
  /** Otkazani termini koji čekaju nadoknadu i tiču se ovog prikaza. Prevlače se u mrežu. */
  tray?: Placement[];
  shown: Placement[];
  /** Događaji koji se prikazuju: u prikazu po učionici, oni u toj učionici. */
  events?: Event[];
  /** Događaj čiji je oblačić otvoren. */
  activeEventId?: number | null;
  onEventClick?: (event: Event) => void;
  onCancel?: (placement: Placement) => void;
  /** Zaključava ili otključava smeštaj. Postoji samo u tipskoj nedelji verzije koja se menja. */
  onLock?: (placement: Placement) => void;
  mode: Mode;
  selectedId: number;
  /** Dostupnost po nastavniku, u tipskoj nedelji. Senči mrežu i označava časove u terminu „ne može”. */
  windows?: Map<number, Marks>;
  /** Bez ovoga se časovi ne mogu prevlačiti. Učionice su ponuđene kad dosadašnja nije slobodna. */
  onMove?: (placement: Placement, target: Target, rooms: Room[] | null) => void;
  /** Bez ovoga se događaji ne mogu prevlačiti. Učionica ostaje ista. */
  onEventMove?: MoveEvent;
  /** U prikazu po učionici: nov događaj nacrtan po praznim slotovima. Bez ovoga se ne crta. */
  onPaint?: (day: number, start_slot: number, duration_slots: number) => void;
}) {
  const slots = Array.from({ length: schedule.slots_per_day }, (_, slot) => slot);
  const { slotStart, range } = times(schedule);
  const columns = useRef(new Map<number, HTMLDivElement>());
  const [drag, setDrag] = useState<Drag | null>(null);
  // Događaj koji se upravo crta, dok se miš ne pusti.
  const [painted, setPainted] = useState<{ day: number; start_slot: number; duration_slots: number } | null>(null);
  // Događaj koji se drži, i termin nad kojim je.
  const [eventDrag, setEventDrag] = useState<{ event: Event; target: Target | null } | null>(null);
  // Događaj kome se povlači ivica, sa trajanjem koje bi imao da se miš pusti.
  const [resized, setResized] = useState<{ id: number; start_slot: number; duration_slots: number } | null>(null);
  // Dok se čas drži, senči se mreža njegovog nastavnika. Inače, u prikazu po nastavniku, mreža izabranog.
  const shade = drag
    ? windows?.get(drag.placement.teacher.id)
    : mode === "nastavnik"
      ? windows?.get(selectedId)
      : undefined;
  const inUnavailable = (placement: Placement) =>
    landing(windows?.get(placement.teacher.id), placement.day, placement.start_slot, placement.duration_slots)
      .unavailable > 0;

  /** Dan i slot ispod pokazivača, ili ništa ako pokazivač nije nad mrežom. */
  function targetAt(x: number, y: number, grabbed: number, duration: number): Target | null {
    for (const [day, column] of columns.current) {
      const rect = column.getBoundingClientRect();
      if (x < rect.left || x >= rect.right || y < rect.top || y >= rect.bottom) continue;
      const slot = Math.floor(((y - rect.top) / rect.height) * schedule.slots_per_day) - grabbed;
      return { day, slot: Math.max(0, Math.min(slot, schedule.slots_per_day - duration)) };
    }
    return null;
  }

  /** Ishod ispuštanja. Dan van semestra ne prima ni nadoknadu, a učionicu zauzimaju i događaji. */
  function judge(placement: Placement, target: Target, busy: Map<number, Set<number>>): Drop {
    if (isOutside(schedule, target.day)) return { kind: "invalid" };
    const wanted = isUnplaced(placement)
      ? (schedule.unplaced.find((item) => item.class_session_id === placement.class_session_id)?.required_room_type ?? null)
      : null;
    return dropAt(placement, target, busy, [...placements, ...blockers], rooms, schedule.slots_per_day, wanted);
  }

  /** `fromTray` je otkazan termin iz trake: nema svoje mesto u mreži, pa se hvata za početak. */
  function grab(event: ReactPointerEvent<HTMLElement>, placement: Placement, fromTray = false) {
    if (event.button !== 0 || !onMove) return;
    const column = fromTray ? [...columns.current.values()][0] : columns.current.get(placement.day);
    if (!column) return;
    const slotHeight = column.getBoundingClientRect().height / schedule.slots_per_day;
    const offset = event.clientY - event.currentTarget.getBoundingClientRect().top;
    // Slot časa za koji je uhvaćen, da čas ne skoči pod pokazivač svojim početkom.
    const grabbed = fromTray ? 0 : Math.max(0, Math.min(Math.floor(offset / slotHeight), placement.duration_slots - 1));
    const conflicts = conflictsOf(placement, placements);
    const shownIds = new Set(shown.map((item) => item.id));
    const hidden = conflicts.filter((other) => !shownIds.has(other.id));
    const busy = busySlots(conflicts);
    let target: Target | null = null;

    trackDrag(event, {
      move(x, y) {
        target = targetAt(x, y, grabbed, placement.duration_slots);
        setDrag({ placement, hidden, busy, target });
      },
      cancel() {
        setDrag(null);
      },
      drop() {
        setDrag(null);
        const moved = fromTray || (target && (target.day !== placement.day || target.slot !== placement.start_slot));
        if (!target || !moved) return;
        const drop = judge(placement, target, busy);
        if (drop.kind === "move") onMove?.(placement, target, null);
        if (drop.kind === "chooseRoom") onMove?.(placement, target, drop.rooms);
      },
    });
  }

  /** Ishod puštanja događaja u termin: dan van semestra ga ne prima, a učionica mora da bude slobodna. */
  function judgeEvent(event: Event, target: Target) {
    if (isOutside(schedule, target.day)) return "outside";
    const own = blocker(event).id;
    const others = [...placements, ...blockers].filter((other) => other.id !== own);
    return eventDrop(event, { ...target, roomId: event.room.id }, others, schedule.slots_per_day);
  }

  /** Hvata događaj. Pomera se u drugi dan i sat iste učionice, a trajanje ostaje. */
  function grabEvent(pointer: ReactPointerEvent<HTMLElement>, event: Event) {
    if (pointer.button !== 0 || !onEventMove) return;
    const column = columns.current.get(event.day);
    if (!column) return;
    const slotHeight = column.getBoundingClientRect().height / schedule.slots_per_day;
    const offset = pointer.clientY - pointer.currentTarget.getBoundingClientRect().top;
    const grabbed = Math.max(0, Math.min(Math.floor(offset / slotHeight), event.duration_slots - 1));
    let target: Target | null = null;

    trackDrag(pointer, {
      move(x, y) {
        target = targetAt(x, y, grabbed, event.duration_slots);
        setEventDrag({ event, target });
      },
      cancel() {
        setEventDrag(null);
      },
      drop() {
        setEventDrag(null);
        if (target && judgeEvent(event, target) === "move") onEventMove(event, target.day, target.slot, event.room.id);
      },
    });
  }

  /** Povlači početak ili kraj događaja. Ivica staje na susednom zauzetom terminu u toj učionici. */
  function resizeEvent(pointer: ReactPointerEvent<HTMLElement>, event: Event, edge: Edge) {
    const column = columns.current.get(event.day);
    if (pointer.button !== 0 || !onEventMove || !column) return;
    const own = blocker(event).id;
    const others = [...placements, ...blockers].filter((other) => other.id !== own);
    const range = freeRange(takenSlots(others, event.room.id, event.day), event.start_slot, schedule.slots_per_day);
    if (!range) return;
    let span = { start_slot: event.start_slot, duration_slots: event.duration_slots };

    trackDrag(pointer, {
      move(_x, y) {
        const rect = column.getBoundingClientRect();
        const boundary = Math.round(((y - rect.top) / rect.height) * schedule.slots_per_day);
        span = resizeSpan(event, edge, boundary, range);
        setResized({ id: event.id, ...span });
      },
      cancel() {
        setResized(null);
      },
      drop() {
        setResized(null);
        if (span.start_slot === event.start_slot && span.duration_slots === event.duration_slots) return;
        onEventMove(event, event.day, span.start_slot, event.room.id, span.duration_slots);
      },
    });
  }

  /**
   * Crta nov događaj od slota na kom je pritisnuto. Raste samo do prvog zauzetog slota,
   * a na zauzetom slotu i na danu van semestra ne počinje. Klik bez povlačenja je jedan slot.
   */
  function paint(event: ReactPointerEvent<HTMLElement>, day: number) {
    if (event.button !== 0 || !onPaint || isOutside(schedule, day)) return;
    if ((event.target as Element).closest(".block")) return;
    const column = event.currentTarget;
    const slotAt = (y: number) => {
      const rect = column.getBoundingClientRect();
      const slot = Math.floor(((y - rect.top) / rect.height) * schedule.slots_per_day);
      return Math.max(0, Math.min(slot, schedule.slots_per_day - 1));
    };
    const pressed = slotAt(event.clientY);
    const occupancy = [...placements, ...blockers];
    const range = freeRange(takenSlots(occupancy, selectedId, day), pressed, schedule.slots_per_day);
    if (!range) return;
    let span = paintSpan(pressed, pressed, range);

    trackDrag(event, {
      move(_x, y) {
        span = paintSpan(pressed, slotAt(y), range);
        setPainted({ day, ...span });
      },
      cancel() {
        setPainted(null);
      },
      drop() {
        setPainted(null);
        onPaint(day, span.start_slot, span.duration_slots);
      },
      click() {
        onPaint(day, span.start_slot, span.duration_slots);
      },
    });
  }

  return (
    <>
      {tray.length > 0 && onMove && (
        <div className="tray">
          <span>{tray.some(isUnplaced) ? s.schedule.unplaced.tray : s.schedule.makeup.tray}</span>
          {tray.map((item) => (
            <div
              key={item.id}
              className={`tray-item${drag?.placement.id === item.id ? " dragged" : ""}`}
              onPointerDown={(event) => grab(event, item, true)}
            >
              {isUnplaced(item)
                ? s.schedule.unplaced.trayItem(
                    item.course.name,
                    s.allocations.classTypes[item.class_type],
                    item.teacher.last_name,
                  )
                : s.schedule.makeup.trayItem(
                    item.course.name,
                    s.allocations.classTypes[item.class_type],
                    formatDay(item.original_date!),
                  )}
            </div>
          ))}
        </div>
      )}
    <div
      className={`schedule${drag || painted || eventDrag || resized ? " dragging" : ""}`}
      style={{ gridTemplateColumns: `3.5rem repeat(${schedule.days.length}, minmax(0, 1fr))` }}
    >
      <div />
      {schedule.days.map((day) => (
        <div key={day} className={`schedule-day${isClosed(schedule, day) ? " closed" : ""}`}>
          {dayName(schedule, day)}
          {isClosed(schedule, day) && <small>{closedLabel(schedule, day)}</small>}
        </div>
      ))}
      <div className="schedule-times">
        {slots.map((slot) => (
          <div key={slot}>{slotStart(slot)}</div>
        ))}
      </div>
      {schedule.days.map((day) => (
        <div
          key={day}
          ref={(element) => {
            if (element) columns.current.set(day, element);
            else columns.current.delete(day);
          }}
          className={`schedule-column${isClosed(schedule, day) ? " closed" : ""}${onPaint && !isOutside(schedule, day) ? " paintable" : ""}`}
          style={{ height: `calc(${slots.length} * var(--slot))` }}
          onPointerDown={onPaint && ((event) => paint(event, day))}
        >
          {shade &&
            slots
              .filter((slot) => stateOf(shade, day, slot) !== "free")
              .map((slot) => (
                <div
                  key={`shade-${slot}`}
                  className={`shade cell-${stateOf(shade, day, slot)}`}
                  style={{ "--start": slot } as CSSProperties}
                />
              ))}
          {layout([...shown, ...(drag?.hidden ?? [])].filter((placement) => placement.day === day)).map((item) => (
            <Block
              key={item.placement.id}
              item={item}
              mode={mode}
              selectedId={selectedId}
              time={range(item.placement)}
              dragged={drag?.placement.id === item.placement.id}
              ghost={drag?.hidden.includes(item.placement) ?? false}
              unavailable={inUnavailable(item.placement)}
              onGrab={onMove && grab}
              onCancel={onCancel}
              onLock={onLock}
            />
          ))}
          {events
            .filter((event) => event.day === day)
            .map((saved) => (resized?.id === saved.id ? { ...saved, ...resized } : saved))
            .map((event) => (
              <button
                key={`event-${event.id}`}
                type="button"
                className={`block event${event.id === NEW_EVENT_ID ? " draft" : ""}${event.id === activeEventId ? " editing" : ""}${onEventMove ? " movable" : ""}${eventDrag?.event.id === event.id ? " dragged" : ""}`}
                onPointerDown={onEventMove && ((pointer) => grabEvent(pointer, event))}
                style={{ "--start": event.start_slot, "--duration": event.duration_slots, left: 0, width: "100%" } as CSSProperties}
                disabled={!onEventClick}
                onClick={() => onEventClick?.(event)}
                {...(event.id === activeEventId && { [EVENT_ANCHOR]: "" })}
              >
                {onEventMove && (
                  <EventHandles
                    onGrab={(pointer, edge) => resizeEvent(pointer, events.find((own) => own.id === event.id)!, edge)}
                  />
                )}
                <strong>{event.title || s.schedule.events.untitled}</strong>
                <span className="block-kind">
                  {s.schedule.events.event} · {eventTime(schedule, event)}
                </span>
              </button>
            ))}
          {painted?.day === day && (
            <div
              className="block event draft"
              style={{ "--start": painted.start_slot, "--duration": painted.duration_slots, left: 0, width: "100%" } as CSSProperties}
            >
              <strong>{s.schedule.events.untitled}</strong>
              <span className="block-kind">{eventTime(schedule, painted)}</span>
            </div>
          )}
          {eventDrag?.target?.day === day &&
            (() => {
              const drop = judgeEvent(eventDrag.event, eventDrag.target);
              return (
                <div
                  className={`drop-preview ${drop === "move" || drop === "same" ? "move" : "invalid"}`}
                  style={{ "--start": eventDrag.target.slot, "--duration": eventDrag.event.duration_slots } as CSSProperties}
                >
                  {drop === "taken" && <span>{s.schedule.day.roomBusy}</span>}
                </div>
              );
            })()}
          {drag?.target?.day === day && (
            <div
              className={`drop-preview ${judge(drag.placement, drag.target, drag.busy).kind}`}
              style={{ "--start": drag.target.slot, "--duration": drag.placement.duration_slots } as CSSProperties}
            />
          )}
        </div>
      ))}
    </div>
    </>
  );
}

export default function SchedulePage() {
  const semesters = useLoad(api.semesters, []);
  // Najnoviji semestar je prvi u spisku.
  const semester = semesters.data?.[0] ?? null;
  const [params, setParams] = useSearchParams();
  // Pokrenut semestar se gleda po nedeljama. Ništa znači tipsku nedelju.
  const week =
    semester?.start_date && semester.end_date ? selectedWeek(params, semester.start_date, semester.end_date) : null;
  const versions = useLoad(
    () => (semester === null ? Promise.resolve(null) : api.scheduleVersions(semester.id)),
    [semester?.id],
  );
  // Po datumima se gleda samo konačna verzija, pa izbor važi za tipsku nedelju.
  const chosenVersion = week === null && versions.data ? selectedVersion(versions.data, params.get(VERSION_PARAM)) : null;
  const schedule = useLoad(
    () =>
      semester === null || versions.data === null
        ? Promise.resolve(null)
        : api.schedule(semester.id, week, chosenVersion),
    [semester?.id, week, chosenVersion, versions.data === null],
  );
  const rooms = useLoad(api.rooms, []);
  // Dostupnost nastavnika važi samo za tipsku nedelju.
  const availability = useLoad(
    () => (semester === null || week !== null ? Promise.resolve(null) : api.availability(semester.id)),
    [semester?.id, week],
  );
  const windows = useMemo(
    () => new Map((availability.data?.teachers ?? []).map((row) => [row.teacher.id, marksOf(row.availability)])),
    [availability.data],
  );
  const anyWindows = useMemo(() => [...windows.values()].some((marks) => marks.size > 0), [windows]);
  // Broj sačuvanih pomeranja, da se ocena ponovo učita posle svakog.
  const [moves, setMoves] = useState(0);
  const versionId = schedule.data?.version?.id ?? null;
  const evaluation = useLoad(
    () => (versionId === null || week !== null ? Promise.resolve(null) : api.evaluation(versionId)),
    [versionId, week, moves],
  );
  // Pomereni časovi, preko onoga što je učitano. Odgovor servera zamenjuje pretpostavku.
  const [moved, setMoved] = useState<Record<number, Placement>>({});
  // Termin u kom je bio poslednji pomeren čas, za poništavanje.
  const [lastMove, setLastMove] = useState<Placement | null>(null);
  const [moveError, setMoveError] = useState<string | null>(null);
  // Pomeranje je sačuvano, ali uz upozorenje, na primer za učionicu drugog tipa.
  const [moveWarning, setMoveWarning] = useState<string | null>(null);
  // Čas koji se drži u mreži dana, da bi kartice dana mogle da ga prime.
  const [dayDrag, setDayDrag] = useState<DragDays | null>(null);

  // Ispuštanje koje čeka izbor učionice.
  const [roomChoice, setRoomChoice] = useState<{ placement: Placement; target: Target; rooms: Room[] } | null>(null);
  const [chosenRoom, setChosenRoom] = useState(0);
  // Događaj koji se unosi ili menja u oblačiću. Dok nije sačuvan, raspored ga crta iz ovih polja.
  const [eventDraft, setEventDraft] = useState<EventDraft | null>(null);
  const closeEvent = useCallback(() => setEventDraft(null), []);
  // Veza sa stranice „Događaji” traži da se otvori oblačić jednog događaja. Otvara se kad se njegova nedelja učita.
  const wantedEvent = params.get(EVENT_PARAM);
  useEffect(() => {
    if (wantedEvent === null || !schedule.data || schedule.loading) return;
    const event = schedule.data.events.find((candidate) => String(candidate.id) === wantedEvent);
    if (event) setEventDraft(draftOf(event));
    const next = new URLSearchParams(params);
    next.delete(EVENT_PARAM);
    setParams(next, { replace: true });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [wantedEvent, schedule.data, schedule.loading]);
  // Događaj pomeren prevlačenjem, dok se raspored ponovo ne učita. Važi samo nad podacima nad kojima je pomeren.
  const [eventShift, setEventShift] = useState<{ base: Schedule; event: Event } | null>(null);
  // Događaj kakav je bio pre poslednjeg prevlačenja, za poništavanje.
  const [lastEventMove, setLastEventMove] = useState<Event | null>(null);
  // Termin izabrane nedelje koji se otkazuje.
  const [cancelling, setCancelling] = useState<Placement | null>(null);
  // Redovan termin izabrane nedelje koji je prevučen i čeka izbor: samo on, ili on i svi naredni.
  const [scope, setScope] = useState<ScopeChoice | null>(null);

  /**
   * Pomera termin u izabranoj nedelji. Otkazan termin ili postojeća nadoknada odmah dobija
   * novo mesto. Za redovan termin se prvo pita da li se pomera samo on ili on i svi naredni,
   * pa se čuva iz tog dijaloga. Vraća poruku greške ili ništa.
   */
  async function moveInWeek(
    placement: Placement,
    target: Target,
    room: Placement["room"],
    warning: string | null = null,
  ): Promise<string | null> {
    const date = schedule.data?.week?.days.find((candidate) => candidate.day === target.day)?.date;
    if (!semester || !date) return s.schedule.moveError;
    if (placement.change_id === null) {
      setScope({ placement, target, room, warning });
      return null;
    }
    try {
      await api.setMakeup(placement.change_id, { date, start_slot: target.slot, room_id: room.id });
      if (warning) setMoveWarning(warning);
      schedule.reload();
      return null;
    } catch (error) {
      return error instanceof ApiError && error.message ? error.message : s.schedule.moveError;
    }
  }

  /** Poništavanje poslednjeg pomeranja postoji samo u tipskoj nedelji. */
  function remember(placement: Placement) {
    if (week === null) setLastMove(placement);
  }

  /** Uklanja nadoknadu. Termin se vraća među one koji čekaju. */
  async function removeMakeup(placement: Placement) {
    setMoveError(null);
    try {
      await api.removeMakeup(placement.change_id!);
      schedule.reload();
    } catch (error) {
      setMoveError(error instanceof ApiError && error.message ? error.message : s.schedule.makeup.removeError);
    }
  }

  /** Pomera čas odmah, pa ga vraća ako server odbije. Vraća poruku greške, ili ništa ako je sačuvano. */
  async function move(
    placement: Placement,
    target: Target,
    room = placement.room,
    warning: string | null = null,
  ): Promise<string | null> {
    if (week !== null) return moveInWeek(placement, target, room, warning);
    if (isUnplaced(placement)) {
      // Neraspoređen čas dobija smeštaj. Spisak i mreža se čitaju ponovo.
      try {
        await api.placeClass(schedule.data!.version!.id, placement.class_session_id, target.day, target.slot, room.id);
        setMoves((previous) => previous + 1);
        schedule.reload();
        return null;
      } catch (error) {
        return error instanceof ApiError && error.message ? error.message : s.schedule.unplaced.placeError;
      }
    }
    setMoved((previous) => ({
      ...previous,
      [placement.id]: { ...placement, day: target.day, start_slot: target.slot, room },
    }));
    try {
      const saved = await api.movePlacement(placement.id, target.day, target.slot, room.id);
      setMoved((previous) => ({ ...previous, [saved.id]: saved }));
      setMoves((previous) => previous + 1);
      // Termin u kom nastavnik ne može se ne odbija, nego se na njega upozorava.
      const marks = windows.get(placement.teacher.id);
      if (landing(marks, target.day, target.slot, placement.duration_slots).unavailable > 0) {
        setMoveWarning(s.schedule.availability.movedIntoUnavailable(placement.course.name, teacherName(placement)));
      }
      return null;
    } catch (error) {
      setMoved((previous) => ({ ...previous, [placement.id]: placement }));
      return error instanceof ApiError && error.message ? error.message : s.schedule.moveError;
    }
  }

  async function moveAndRemember(placement: Placement, target: Target, rooms: Room[] | null) {
    setMoveError(null);
    setMoveWarning(null);
    if (rooms) {
      setChosenRoom(rooms[0].id);
      setRoomChoice({ placement, target, rooms });
      return;
    }
    const error = await move(placement, target);
    if (error) setMoveError(error);
    else remember(placement);
  }

  /** Pomeranje iz mreže dana, gde se učionica bira samim ispuštanjem. */
  const moveInRoom: MoveInRoom = async (placement, target, room, warning) => {
    setMoveError(null);
    setMoveWarning(null);
    const warned = warning ? s.schedule.day.movedWithWarning(placement.course.name, warning) : null;
    const error = await move(placement, target, { id: room.id, name: room.name }, warned);
    if (error) {
      setMoveError(error);
      return;
    }
    remember(placement);
    // U izabranoj nedelji se upozorenje prikazuje tek kad se pomeranje sačuva.
    if (warned && week === null) setMoveWarning((previous) => (previous ? `${warned} ${previous}` : warned));
  };

  async function moveToChosenRoom() {
    if (!roomChoice) return;
    const room = roomChoice.rooms.find((candidate) => candidate.id === chosenRoom)!;
    const error = await move(roomChoice.placement, roomChoice.target, { id: room.id, name: room.name });
    // Dijalog ostaje otvoren i prikazuje razlog.
    if (error) throw new ApiError(409, error, false);
    // Smeštanje neraspoređenog časa nije pomeranje, pa nema šta da se poništi.
    if (!isUnplaced(roomChoice.placement)) remember(roomChoice.placement);
    setRoomChoice(null);
  }

  /** Zaključava ili otključava smeštaj i čuva odmah. */
  async function toggleLock(placement: Placement) {
    setMoveError(null);
    setMoveWarning(null);
    try {
      const saved = await api.setPlacementLock(placement.id, !placement.locked);
      setMoved((previous) => ({ ...previous, [saved.id]: saved }));
    } catch (error) {
      setMoveError(error instanceof ApiError && error.message ? error.message : s.schedule.lock.error);
    }
  }

  async function undo() {
    if (!lastMove) return;
    setMoveError(null);
    setMoveWarning(null);
    const current = moved[lastMove.id] ?? lastMove;
    const error = await move(current, { day: lastMove.day, slot: lastMove.start_slot }, lastMove.room);
    if (error) setMoveError(error);
    else setLastMove(null);
  }

  async function undoEvent() {
    if (!lastEventMove) return;
    setMoveError(null);
    setMoveWarning(null);
    try {
      await api.updateEvent(lastEventMove.id, inputOf(lastEventMove));
      setLastEventMove(null);
      schedule.reload();
    } catch (error) {
      setMoveError(error instanceof ApiError && error.message ? error.message : s.schedule.moveError);
    }
  }

  if (semesters.failed || versions.failed || schedule.failed) {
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

  const moveBar = (moveError || moveWarning || lastMove || lastEventMove) && (
    <div className="move-bar">
      {moveError && <p className="message error">{moveError}</p>}
      {moveWarning && <p className="message warning">{moveWarning}</p>}
      {lastMove && (
        <button type="button" onClick={undo}>
          {s.schedule.undo(lastMove.course.name)}
        </button>
      )}
      {lastEventMove && (
        <button type="button" onClick={undoEvent}>
          {s.schedule.events.undo(lastEventMove.title)}
        </button>
      )}
    </div>
  );

  // Konačna verzija pokrenutog semestra se ne menja, pa u njoj nema prevlačenja.
  const editable = semester.start_date === null || schedule.data.version.status === "draft";
  // U izabranoj nedelji se pomera samo termin te nedelje.
  const canMove = editable || week !== null;
  // Sačuvani događaji nedelje. Upravo pomeren je već na novom mestu, pre nego što server odgovori.
  const data = schedule.data;
  const savedEvents =
    eventShift?.base === data
      ? data.events.map((event) => (event.id === eventShift.event.id ? eventShift.event : event))
      : data.events;
  const blockers = savedEvents.map(blocker);
  /** Na redovnom terminu otkazuje, a na nadoknadi uklanja nadoknadu. U tipskoj nedelji ne postoji. */
  const cancelOrRemove =
    week === null
      ? undefined
      : (placement: Placement) => (placement.change_id !== null ? removeMakeup(placement) : setCancelling(placement));
  const semesterBar = <SemesterBar semester={semester} onChange={semesters.reload} onDatesChange={schedule.reload} />;
  /** Otvara drugi prikaz. Izabrana nedelja ostaje, a sve ostalo iz adrese se odbacuje. */
  const show = (values: Record<string, string>) => {
    const next = new URLSearchParams(values);
    for (const name of [WEEK_PARAM, VERSION_PARAM]) {
      const kept = params.get(name);
      if (kept) next.set(name, kept);
    }
    setParams(next);
  };
  /** Prikazuje drugu verziju. Ništa znači da izbor nije u adresi, pa se prikazuje konačna ili najnoviji nacrt. */
  const showVersion = (versionId: string | null) => {
    const next = new URLSearchParams(params);
    if (versionId === null) next.delete(VERSION_PARAM);
    else next.set(VERSION_PARAM, versionId);
    setLastMove(null);
    setMoveError(null);
    setMoveWarning(null);
    setParams(next);
  };
  const shownVersion = versions.data?.find((version) => version.id === schedule.data?.version?.id) ?? null;
  // Verzija se bira i menja u tipskoj nedelji. Po datumima se gleda samo konačna.
  const versionPicker = week === null && versions.data && shownVersion && (
    <>
      <Field label={s.schedule.versions.field}>
        <select value={shownVersion.id} onChange={(event) => showVersion(event.target.value)}>
          {versions.data.map((version) => (
            <option key={version.id} value={version.id}>
              {versionLabel(version)}
            </option>
          ))}
        </select>
      </Field>
      <VersionActions
        key={shownVersion.id}
        version={shownVersion}
        finalVersion={versions.data.find((version) => version.status === "final" && version.id !== shownVersion.id) ?? null}
        started={semester.start_date !== null}
        onChanged={(show) => {
          showVersion(show === null ? null : String(show));
          versions.reload();
          schedule.reload();
        }}
      />
    </>
  );
  const weekPicker = semester.start_date && semester.end_date && (
    <Field label={s.schedule.weeks.field}>
      <WeekPicker
        startDate={semester.start_date}
        endDate={semester.end_date}
        week={week}
        onChange={(value) => {
          const next = new URLSearchParams(params);
          if (value === null) next.delete(WEEK_PARAM);
          else next.set(WEEK_PARAM, value);
          setParams(next);
        }}
      />
    </Field>
  );
  const summary = week === null ? s.schedule.summary : s.schedule.weekSummary;
  const view: View = VIEWS.find((candidate) => candidate === params.get("po")) ?? "grupa";
  const weekDays = schedule.data.week?.days ?? [];
  // Događaji kako se crtaju: onaj koji se unosi ili menja je tamo gde ga polja oblačića stavljaju.
  const shownEvents = withDraft(savedEvents, eventDraft, weekDays, rooms.data ?? []);
  const activeEventId = eventDraft && (eventDraft.id ?? NEW_EVENT_ID);

  /** Otvara oblačić događaja. Nesačuvan događaj i onaj koji je već otvoren ostaju kako jesu. */
  const openEvent = (event: Event) => {
    if (event.id === NEW_EVENT_ID || event.id === eventDraft?.id) return;
    setEventDraft(draftOf(event));
  };

  /**
   * Postavlja nesačuvan događaj na prvi slobodan termin: redom po zadatim danima, od zadatog
   * slota, u prvoj slobodnoj od zadatih učionica. Dani van semestra se preskaču.
   */
  const newEvent = (days: number[], roomIds: number[], fromSlot = 0) => {
    const data = schedule.data!;
    const open = days.filter((candidate) => weekDays.some((dated) => dated.day === candidate && dated.in_semester));
    const occupancy = occupancyOf(data, null);
    const free =
      firstFree(occupancy, roomIds, open, data.slots_per_day, fromSlot) ??
      firstFree(occupancy, roomIds, open, data.slots_per_day);
    setMoveWarning(null);
    setMoveError(free ? null : s.schedule.events.noFreeSlot);
    if (!free) return null;
    const date = weekDays.find((dated) => dated.day === free.day)!.date;
    setEventDraft({ id: null, title: "", date, start_slot: free.start_slot, duration_slots: 1, room_id: free.room_id });
    return free;
  };

  /**
   * Pomera događaj prevučen u rasporedu, ili mu menja trajanje, i čuva odmah. Događaj čiji je oblačić otvoren se ne
   * čuva, nego se pomera u poljima oblačića.
   */
  const moveEvent: MoveEvent = async (event, day, start_slot, room_id, duration_slots = event.duration_slots) => {
    const date = weekDays.find((dated) => dated.day === day)?.date;
    const room = rooms.data?.find((candidate) => candidate.id === room_id);
    if (!date || !room) return;
    if (eventDraft && (eventDraft.id ?? NEW_EVENT_ID) === event.id) {
      setEventDraft({ ...eventDraft, date, start_slot, duration_slots, room_id });
      return;
    }
    setMoveError(null);
    setMoveWarning(null);
    const moved = { ...event, date, day, start_slot, duration_slots, room: { id: room.id, name: room.name } };
    setEventShift({ base: data, event: moved });
    try {
      await api.updateEvent(event.id, inputOf(moved));
      setLastEventMove(event);
      schedule.reload();
    } catch (error) {
      setEventShift(null);
      setMoveError(error instanceof ApiError && error.message ? error.message : s.schedule.moveError);
    }
  };

  /** Posle čuvanja raspored prelazi tamo gde je događaj: u njegovu nedelju, dan ili učionicu. */
  const eventSaved = (saved: Event) => {
    setEventDraft(null);
    setLastEventMove(null);
    const next = new URLSearchParams(params);
    if (mondayOf(saved.date) !== week) next.set(WEEK_PARAM, mondayOf(saved.date));
    if (view === "sve") next.set("dan", String(saved.day));
    if (view === "ucionica") next.set("id", String(saved.room.id));
    setParams(next);
    schedule.reload();
  };

  /**
   * Otkazani termini, dijalozi i oblačić događaja. `counted` su događaji nedelje koje prikaz
   * crta i učionica na koju je sveden, za vezu ka stranici događaja. Ništa kad ih prikaz ne crta.
   */
  const eventsPanel = (counted: { events: Event[]; roomId: number | null } | null) => {
    const data = schedule.data!;
    if (data.week === null) return null;
    return (
      <>
        <PendingList schedule={data} onChange={schedule.reload} />
        <PermanentList schedule={data} onChange={schedule.reload} />
        {scope && (
          <ScopeDialog
            semester={semester}
            schedule={data}
            choice={scope}
            onClose={() => setScope(null)}
            onSaved={() => {
              if (scope.warning) setMoveWarning(scope.warning);
              setScope(null);
              schedule.reload();
            }}
          />
        )}
        {cancelling && (
          <CancelDialog
            semester={semester}
            schedule={data}
            placement={cancelling}
            onClose={() => setCancelling(null)}
            onSaved={() => {
              setCancelling(null);
              schedule.reload();
            }}
          />
        )}
        {counted && (
          <p className="message">
            <Link to={weekEventsLink(data.week.start, addDays(data.week.start, 6), counted.roomId)}>
              {(counted.roomId === null ? s.events.inWeek : s.events.inWeekRoom)(counted.events.length)}
            </Link>
          </p>
        )}
        {eventDraft && (
          <EventPopover
            key={eventDraft.id ?? "new"}
            semester={semester}
            schedule={data}
            rooms={rooms.data ?? []}
            draft={eventDraft}
            onChange={setEventDraft}
            onClose={closeEvent}
            onSaved={eventSaved}
            onDeleted={() => {
              setEventDraft(null);
              setLastEventMove(null);
              schedule.reload();
            }}
          />
        )}
      </>
    );
  };
  // Pomeranja važe za tipsku nedelju. Termini izabrane nedelje stižu sa servera sa datumima.
  const placements =
    week === null ? schedule.data.placements.map((placement) => moved[placement.id] ?? placement) : schedule.data.placements;
  const viewSwitch = (
    <Field label={s.schedule.viewBy}>
      <div className="segmented">
        {VIEWS.map((candidate) => (
          <button
            key={candidate}
            type="button"
            className={candidate === view ? "primary" : undefined}
            onClick={() => show({ po: candidate })}
          >
            {s.schedule.modes[candidate]}
          </button>
        ))}
      </div>
    </Field>
  );

  if (view === "sve") {
    const filter = readFilter(params);
    const day = schedule.data.days.find((candidate) => String(candidate) === params.get("dan")) ?? null;
    const requestedSlot = Number(params.get("sat"));
    const slot =
      day !== null && params.has("sat") && Number.isInteger(requestedSlot) && requestedSlot >= 0 && requestedSlot < schedule.data.slots_per_day
        ? requestedSlot
        : null;
    /** Otvara nedelju, dan ili sat, a filter ostaje. */
    const open = (nextDay: number | null, nextSlot: number | null = null) => {
      const next = new URLSearchParams(params);
      for (const [name, value] of [["dan", nextDay], ["sat", nextSlot]] as const) {
        if (value === null) next.delete(name);
        else next.set(name, String(value));
      }
      setParams(next);
    };
    return (
      <>
        <h1>{s.schedule.title}</h1>
        {semesterBar}
        <div className="filters">
          {viewSwitch}
          {weekPicker}
          {versionPicker}
          <Field label={s.schedule.day.show}>
            <DayTabs
              schedule={schedule.data}
              day={day}
              onSelect={(nextDay) => open(nextDay, nextDay === null ? null : slot)}
              dragging={dayDrag}
            />
          </Field>
          {week !== null && (
            <button
              type="button"
              className="add-event"
              title={s.schedule.events.addHint}
              onClick={() => {
                const ordered = buildings(rooms.data ?? []).flatMap((building) => building.rooms.map((room) => room.id));
                const free = newEvent(day === null ? schedule.data!.days : [day], ordered, slot ?? 0);
                if (free && day === null) open(free.day);
              }}
            >
              {s.schedule.events.add}
            </button>
          )}
        </div>
        <FilterChips placements={placements} filter={filter} onChange={(next) => setParams(writeFilter(params, next))} />
        <p className="count">
          {summary(
            schedule.data.version.name,
            semesterLabel(semester),
            placements.filter((placement) => matches(placement, filter)).length,
          )}
        </p>
        {evaluation.data && <VersionScore evaluation={evaluation.data} />}
        {week === null && <UnplacedList unplaced={schedule.data.unplaced} />}
        <p className="message">
          {day === null
            ? s.schedule.week.hint
            : `${s.schedule.day.hint}${editable ? ` ${s.schedule.day.dragHint}` : week !== null ? ` ${s.schedule.makeup.dayDragHint} ${s.schedule.events.paintHint}` : ""}`}
        </p>
        {moveBar}
        {day !== null && isClosed(schedule.data, day) && (
          <p className="message warning">{s.schedule.weeks.noClasses(closedLabel(schedule.data, day)!)}</p>
        )}
        <Legend placements={placements} />
        {day === null ? (
          <WeekView
            schedule={schedule.data}
            placements={placements}
            rooms={rooms.data ?? []}
            filter={filter}
            onSelect={(cellDay, cellSlot) => open(cellDay, cellSlot)}
          />
        ) : (
          <div className={`day-view${slot !== null ? " with-panel" : ""}`}>
            <DayGrid
              schedule={schedule.data}
              placements={placements}
              rooms={rooms.data ?? []}
              day={day}
              slot={slot}
              filter={filter}
              onSelectSlot={(nextSlot) => open(day, nextSlot)}
              blockers={blockers}
              onMove={canMove ? moveInRoom : undefined}
              events={shownEvents}
              activeEventId={activeEventId}
              onEventClick={openEvent}
              onEventMove={moveEvent}
              onPaint={
                week !== null
                  ? (room_id, start_slot, duration_slots) => {
                      const date = weekDays.find((dated) => dated.day === day)?.date;
                      if (date) setEventDraft({ id: null, title: "", date, start_slot, duration_slots, room_id });
                    }
                  : undefined
              }
              onDragChange={setDayDrag}
            />
            {slot !== null && (
              <HourPanel
                onCancel={cancelOrRemove}
                schedule={schedule.data}
                placements={placements}
                rooms={rooms.data ?? []}
                day={day}
                slot={slot}
                filter={filter}
                onClose={() => open(day)}
              />
            )}
          </div>
        )}
        {eventsPanel({ events: savedEvents, roomId: null })}
      </>
    );
  }

  const mode: Mode = view;
  // Učionica u kojoj je samo događaj nema časove, ali se i ona bira.
  // Neraspoređeni časovi tipske nedelje, kao časovi koji se prevlače iz trake.
  const unplaced = week === null ? schedule.data.unplaced.map(unplacedAsPlacement) : [];
  // Grupa ili nastavnik čiji su svi časovi neraspoređeni i dalje može da se izabere.
  const choices =
    mode === "ucionica"
      ? roomOptions([...placements, ...schedule.data.events])
      : options([...placements, ...unplaced], mode);
  // U prikazu po učionici se ne pomera: tamo bi se pomeranje svodilo na promenu učionice.
  const movable = canMove && mode !== "ucionica";
  const requested = Number(params.get("id"));
  const selectedId = choices.some((choice) => choice.id === requested) ? requested : (choices[0]?.id ?? 0);
  const shown = placements.filter((placement) =>
    subjects(placement, mode).some((option) => option.id === selectedId),
  );

  const allScore = evaluation.data ? windowScore(evaluation.data) : null;
  const teacherScore = evaluation.data ? windowScore(evaluation.data, selectedId) : null;

  return (
    <>
      <h1>{s.schedule.title}</h1>
      {semesterBar}
      <div className="filters">
        {viewSwitch}
        <Combobox
          key={mode}
          label={s.schedule.modes[mode]}
          options={choices}
          value={selectedId}
          onChange={(id) => show({ po: mode, id: String(id) })}
        />
        {weekPicker}
        {versionPicker}
        {mode === "ucionica" && week !== null && (
          <button
            type="button"
            className="add-event"
            title={s.schedule.events.addHint}
            onClick={() => newEvent(schedule.data!.days, [selectedId])}
          >
            {s.schedule.events.add}
          </button>
        )}
      </div>
      <p className="count">{summary(schedule.data.version.name, semesterLabel(semester), shown.length)}</p>
      {evaluation.data && <VersionScore evaluation={evaluation.data} />}
      {week === null && <UnplacedList unplaced={schedule.data.unplaced} />}
      {allScore && teacherScore && anyWindows && (
        <p className="count">
          {s.schedule.availability.score(allScore.score, allScore.hard_violations)}
          {mode === "nastavnik" && (
            <> · {s.schedule.availability.teacherScore(teacherScore.score, teacherScore.hard_violations)}</>
          )}
        </p>
      )}
      {movable && <p className="message">{week === null ? s.schedule.dragHint : s.schedule.makeup.dragHint}</p>}
      {week === null && editable && <p className="message">{s.schedule.lock.hint}</p>}
      {mode === "ucionica" && week !== null && <p className="message">{s.schedule.events.paintHint}</p>}
      <Legend placements={placements} />
      {mode === "nastavnik" && (windows.get(selectedId)?.size ?? 0) > 0 && (
        <div className="legend">
          <span>{s.schedule.availability.legend}</span>
          {MARKED.map((state) => (
            <span key={state} className="legend-item">
              <span className={`swatch cell-${state}`}>{s.availability.glyphs[state]}</span>
              {s.availability.states[state]}
            </span>
          ))}
        </div>
      )}
      {moveBar}
      <Grid
        windows={week === null ? windows : undefined}
        schedule={schedule.data}
        placements={placements}
        rooms={rooms.data ?? []}
        shown={shown}
        mode={mode}
        selectedId={selectedId}
        events={mode === "ucionica" ? shownEvents.filter((event) => event.room.id === selectedId) : []}
        activeEventId={activeEventId}
        onEventClick={openEvent}
        onCancel={cancelOrRemove}
        onLock={week === null && editable ? toggleLock : undefined}
        blockers={blockers}
        tray={(week === null ? (editable ? unplaced : []) : schedule.data.pending.map(waiting))
          .filter((item) => subjects(item, mode).some((option) => option.id === selectedId))}
        onMove={movable ? moveAndRemember : undefined}
        onEventMove={moveEvent}
        onPaint={
          mode === "ucionica" && week !== null
            ? (day, start_slot, duration_slots) => {
                const date = weekDays.find((dated) => dated.day === day)?.date;
                if (date) setEventDraft({ id: null, title: "", date, start_slot, duration_slots, room_id: selectedId });
              }
            : undefined
        }
      />
      {eventsPanel(
        mode === "ucionica"
          ? { events: savedEvents.filter((event) => event.room.id === selectedId), roomId: selectedId }
          : null,
      )}
      {roomChoice && (
        <FormDialog title={s.schedule.chooseRoom} onSave={moveToChosenRoom} onClose={() => setRoomChoice(null)}>
          <p className="wide">
            {isUnplaced(roomChoice.placement)
              ? s.schedule.unplaced.chooseRoom(roomChoice.placement.course.name)
              : s.schedule.roomTaken(roomChoice.placement.course.name, roomChoice.placement.room.name)}
          </p>
          <div className="wide">
            <Field label={s.schedule.room}>
              <select value={chosenRoom} onChange={(event) => setChosenRoom(Number(event.target.value))}>
                {roomChoice.rooms.map((room) => (
                  <option key={room.id} value={room.id}>
                    {roomLabel(room)}
                  </option>
                ))}
              </select>
            </Field>
          </div>
        </FormDialog>
      )}
    </>
  );
}
