import { useEffect, useRef, useState, type CSSProperties, type PointerEvent as ReactPointerEvent } from "react";
import { Link } from "react-router";

import type { Event, Placement, Room, Schedule } from "../api";
import { colorKey, colorStyle } from "../colors";
import { buildings, hour } from "../day";
import { closedLabel, dayName, isClosed, isOutside } from "../dayName";
import { trackDrag } from "../drag";
import {
  blocker,
  busySlots,
  conflictsOf,
  dropInRoom,
  openDays,
  type RoomDrop,
  type RoomTarget,
  type Target,
} from "../scheduleRules";
import { s } from "../strings";
import { clock, slotLabel, slotMinute } from "../time";
import { matches, type Filter } from "../week";
import { eventDrop, freeRange, NEW_EVENT_ID, paintSpan, resizeSpan, takenSlots, type Edge } from "../events";
import { EVENT_ANCHOR, eventTime } from "./Events";
import { useScheduleLink } from "./WeekPicker";


function roomDetails(room: Room): string {
  return [room.room_type, room.capacity && s.schedule.seats(room.capacity)].filter(Boolean).join(" · ");
}

function hourRange(schedule: Schedule, start: number, end: number): string {
  return `${clock(slotMinute(schedule, start))}–${clock(slotMinute(schedule, end))}`;
}

/** Koliko dugo se čas drži nad karticom dana pre nego što se dan otvori. */
const TAB_HOVER_MS = 400;

/** Dok se čas drži: dani u koje može da se pomeri. */
export type DragDays = { open: Set<number> };

/**
 * Kartice zbirnog prikaza: nedelja i dani. Dok se čas drži, zadržavanje nad
 * karticom dana otvara taj dan, a dani u koje čas ne može su prigušeni.
 */
export function DayTabs({
  schedule,
  day,
  onSelect,
  dragging = null,
}: {
  schedule: Schedule;
  day: number | null;
  onSelect: (day: number | null) => void;
  dragging?: DragDays | null;
}) {
  const timer = useRef<number | null>(null);
  const [pending, setPending] = useState<number | null>(null);

  function clear() {
    if (timer.current !== null) window.clearTimeout(timer.current);
    timer.current = null;
    setPending(null);
  }

  // Kad se čas pusti, započeto otvaranje dana se zaboravlja.
  useEffect(() => {
    if (!dragging) clear();
  }, [dragging]);

  function enter(candidate: number) {
    if (!dragging || candidate === day) return;
    clear();
    setPending(candidate);
    timer.current = window.setTimeout(() => {
      timer.current = null;
      setPending(null);
      onSelect(candidate);
    }, TAB_HOVER_MS);
  }

  return (
    <div className={`segmented day-tabs${dragging ? " dragging" : ""}`} role="tablist">
      <button
        type="button"
        role="tab"
        aria-selected={day === null}
        className={day === null ? "primary" : undefined}
        // Dok se čas drži, nedelja se ne otvara, jer bi prevlačenje izgubilo mrežu.
        disabled={dragging !== null}
        onClick={() => onSelect(null)}
      >
        {s.schedule.day.week}
      </button>
      {schedule.days.map((candidate) => {
        const blocked = dragging !== null && !dragging.open.has(candidate);
        const classes = [
          day === candidate ? "primary" : "",
          isClosed(schedule, candidate) ? "closed" : "",
          blocked ? "blocked" : "",
          pending === candidate ? "pending" : "",
        ].filter(Boolean);
        return (
          <button
            key={candidate}
            type="button"
            role="tab"
            aria-selected={day === candidate}
            className={classes.join(" ") || undefined}
            title={
              blocked
                ? s.schedule.day.dayBlocked
                : dragging
                  ? s.schedule.day.dayOpen
                  : (closedLabel(schedule, candidate) ?? undefined)
            }
            onClick={() => onSelect(candidate)}
            onPointerEnter={() => enter(candidate)}
            onPointerLeave={clear}
          >
            {dayName(schedule, candidate)}
          </button>
        );
      })}
    </div>
  );
}

/** Čas kao traka u redu svoje učionice. Pod mišem pokazuje sve podatke i veze. */
function Bar({
  placement,
  schedule,
  faded,
  dragged,
  onGrab,
}: {
  placement: Placement;
  schedule: Schedule;
  faded: boolean;
  dragged: boolean;
  onGrab?: (event: ReactPointerEvent<HTMLElement>, placement: Placement) => void;
}) {
  const link = useScheduleLink();
  const color = colorStyle(colorKey(placement));
  const groups = placement.student_groups.map((group) => group.name).join(", ");
  // Zaključan čas se ne prevlači. Zaključava se i otključava u prikazu po grupi, nastavniku ili učionici.
  const grabbable = onGrab && !placement.locked;
  return (
    <article
      className={`bar ${placement.class_type} ${color.className}${faded ? " faded" : ""}${grabbable ? " movable" : ""}${placement.locked ? " locked" : ""}${dragged ? " dragged" : ""}${placement.change_id !== null ? " makeup" : ""}`}
      style={{ ...color.style, gridColumn: `${placement.start_slot + 1} / span ${placement.duration_slots}` }}
      onPointerDown={grabbable ? (event) => onGrab(event, placement) : undefined}
      title={placement.locked ? s.schedule.lock.locked : undefined}
    >
      <span className="bar-text">
        <strong>
          {placement.locked && `${s.schedule.lock.lockedMark} `}
          {placement.course.name}
        </strong>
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
        <Link to={link("nastavnik", placement.teacher.id)} draggable={false}>
          {placement.teacher.first_name} {placement.teacher.last_name}
        </Link>
        <Link to={link("ucionica", placement.room.id)} draggable={false}>
          {placement.room.name}
        </Link>
        <span className="block-groups">
          {placement.student_groups.map((group) => (
            <Link key={group.id} to={link("grupa", group.id)} draggable={false}>
              {group.name}
            </Link>
          ))}
        </span>
      </span>
    </article>
  );
}

/** Šta piše na pregledu ispod pokazivača dok se čas drži. */
function dropLabel(drop: RoomDrop): string | null {
  if (drop.kind === "move") return drop.warning && s.schedule.day.otherRoomType(drop.warning.roomType);
  if (drop.reason === "people") return s.schedule.day.peopleBusy;
  return drop.reason === "room" ? s.schedule.day.roomBusy : null;
}

type DayDrag = {
  /** Čas koji se drži, ili događaj kao zauzeće učionice. */
  placement: Placement;
  /** Događaj koji se drži. Prazno kad se drži čas. */
  source: Event | null;
  busy: Map<number, Set<number>>;
  target: RoomTarget | null;
};

/** Pomera događaj u dan, početni slot i učionicu izabrane nedelje. Uz trajanje mu menja i trajanje. */
export type MoveEvent = (event: Event, day: number, start_slot: number, roomId: number, duration_slots?: number) => void;

/** Hvatišta na početku i kraju događaja, za promenu trajanja. */
export function EventHandles({ onGrab }: { onGrab: (pointer: ReactPointerEvent<HTMLElement>, edge: Edge) => void }) {
  return (
    <>
      {(["start", "end"] as const).map((edge) => (
        <span
          key={edge}
          className={`event-handle ${edge}`}
          onPointerDown={(pointer) => {
            // Hvatište menja trajanje, a ostatak događaja ga pomera.
            pointer.stopPropagation();
            onGrab(pointer, edge);
          }}
        />
      ))}
    </>
  );
}

/** Pomera čas u novi termin i učionicu. Upozorenje je za učionicu drugog tipa. */
export type MoveInRoom = (placement: Placement, target: Target, room: Room, warning: string | null) => void;

/** Mreža jednog dana: učionice su redovi po zgradama, sati kolone. */
export function DayGrid({
  schedule,
  placements,
  rooms,
  day,
  slot,
  filter,
  onSelectSlot,
  onMove,
  blockers = [],
  events,
  activeEventId = null,
  onEventClick,
  onEventMove,
  onPaint,
  onDragChange,
}: {
  schedule: Schedule;
  placements: Placement[];
  rooms: Room[];
  day: number;
  slot: number | null;
  filter: Filter;
  onSelectSlot: (slot: number | null) => void;
  /** Bez ovoga se časovi ne mogu prevlačiti. */
  onMove?: MoveInRoom;
  /** Ono što zauzima učionice a nije čas: događaji. */
  blockers?: Placement[];
  /** Događaji koji se crtaju, ako nisu oni iz rasporeda: dok se jedan unosi ili menja. */
  events?: Event[];
  /** Događaj čiji je oblačić otvoren. */
  activeEventId?: number | null;
  /** Bez ovoga se događaj ne može otvoriti. */
  onEventClick?: (event: Event) => void;
  /** Bez ovoga se događaji ne mogu prevlačiti. */
  onEventMove?: MoveEvent;
  /** Nov događaj nacrtan po praznom delu reda učionice. Bez ovoga se ne crta. */
  onPaint?: (roomId: number, start_slot: number, duration_slots: number) => void;
  /** Javlja kad čas počne i prestane da se drži, da bi kartice dana mogle da prime čas. */
  onDragChange?: (dragging: DragDays | null) => void;
}) {
  const link = useScheduleLink();
  const slotsPerDay = schedule.slots_per_day;
  const slots = Array.from({ length: slotsPerDay }, (_, index) => index);
  const today = placements.filter((placement) => placement.day === day);
  const eventsToday = (events ?? schedule.events).filter((event) => event.day === day);
  const highlight = slot !== null && <div className="day-highlight" style={{ "--slot-index": slot } as CSSProperties} />;
  const tracks = useRef(new Map<number, HTMLDivElement>());
  const [drag, setDrag] = useState<DayDrag | null>(null);
  // Događaj koji se upravo crta, dok se miš ne pusti.
  const [painted, setPainted] = useState<{ roomId: number; start_slot: number; duration_slots: number } | null>(null);
  const paintable = onPaint !== undefined && !isOutside(schedule, day);
  // Događaj kome se povlači ivica, sa trajanjem koje bi imao da se miš pusti.
  const [resized, setResized] = useState<{ id: number; start_slot: number; duration_slots: number } | null>(null);
  // Dan se može promeniti dok se čas drži, a prevlačenje pamti funkcije iz trenutka kad je čas uhvaćen.
  const dayRef = useRef(day);
  dayRef.current = day;

  const occupancy = [...placements, ...blockers];
  /** Dan van semestra ne prima ni nadoknadu. */
  function judge(current: DayDrag, target: RoomTarget): RoomDrop {
    if (isOutside(schedule, target.day)) return { kind: "invalid", reason: "outside" };
    if (!current.source) return dropInRoom(current.placement, target, current.busy, occupancy, rooms, slotsPerDay);
    // Događaj zauzima samo učionicu, i tip učionice za njega nije upozorenje.
    const others = occupancy.filter((other) => other.id !== current.placement.id);
    const drop = eventDrop(current.source, target, others, slotsPerDay);
    if (drop === "outside") return { kind: "invalid", reason: "outside" };
    return drop === "taken" ? { kind: "invalid", reason: "room" } : { kind: "move", warning: null };
  }

  /** Učionica i slot ispod pokazivača, ili ništa ako pokazivač nije nad nekim redom. */
  function targetAt(x: number, y: number, grabbed: number, duration: number): RoomTarget | null {
    for (const [roomId, track] of tracks.current) {
      const rect = track.getBoundingClientRect();
      if (x < rect.left || x >= rect.right || y < rect.top || y >= rect.bottom) continue;
      const at = Math.floor(((x - rect.left) / rect.width) * slotsPerDay) - grabbed;
      return { day: dayRef.current, slot: Math.max(0, Math.min(at, slotsPerDay - duration)), roomId };
    }
    return null;
  }

  /** `source` je događaj koji se hvata. Tada je `placement` njegovo zauzeće učionice. */
  function grab(event: ReactPointerEvent<HTMLElement>, placement: Placement, source: Event | null = null) {
    if (event.button !== 0 || !(source ? onEventMove : onMove)) return;
    const track = tracks.current.get(placement.room.id);
    if (!track) return;
    const slotWidth = track.getBoundingClientRect().width / slotsPerDay;
    const offset = event.clientX - event.currentTarget.getBoundingClientRect().left;
    // Sat časa za koji je uhvaćen, da čas ne skoči pod pokazivač svojim početkom.
    const grabbed = Math.max(0, Math.min(Math.floor(offset / slotWidth), placement.duration_slots - 1));
    const busy = source ? new Map<number, Set<number>>() : busySlots(conflictsOf(placement, placements));
    let current: DayDrag = { placement, source, busy, target: null };
    let started = false;

    function end() {
      setDrag(null);
      onDragChange?.(null);
    }

    trackDrag(event, {
      move(x, y) {
        if (!started) {
          started = true;
          const days = schedule.days.filter((candidate) => !isOutside(schedule, candidate));
          onDragChange?.({ open: openDays(placement, busy, occupancy, rooms, days, slotsPerDay) });
        }
        current = { ...current, target: targetAt(x, y, grabbed, placement.duration_slots) };
        setDrag(current);
      },
      cancel: end,
      drop() {
        end();
        const { target } = current;
        if (!target) return;
        const same =
          target.day === placement.day && target.slot === placement.start_slot && target.roomId === placement.room.id;
        if (same) return;
        const drop = judge(current, target);
        const room = rooms.find((candidate) => candidate.id === target.roomId);
        if (drop.kind !== "move" || !room) return;
        if (source) onEventMove?.(source, target.day, target.slot, room.id);
        else onMove?.(placement, { day: target.day, slot: target.slot }, room, dropLabel(drop));
      },
    });
  }

  /**
   * Crta nov događaj u redu učionice, od slota na kom je pritisnuto. Raste samo do prvog
   * zauzetog slota, a na zauzetom ne počinje. Klik bez povlačenja je jedan slot.
   */
  function paint(event: ReactPointerEvent<HTMLElement>, roomId: number) {
    if (event.button !== 0 || !onPaint || !paintable) return;
    if ((event.target as Element).closest(".bar")) return;
    const track = event.currentTarget;
    const slotAt = (x: number) => {
      const rect = track.getBoundingClientRect();
      return Math.max(0, Math.min(Math.floor(((x - rect.left) / rect.width) * slotsPerDay), slotsPerDay - 1));
    };
    const pressed = slotAt(event.clientX);
    const range = freeRange(takenSlots(occupancy, roomId, day), pressed, slotsPerDay);
    if (!range) return;
    let span = paintSpan(pressed, pressed, range);

    trackDrag(event, {
      move(x) {
        span = paintSpan(pressed, slotAt(x), range);
        setPainted({ roomId, ...span });
      },
      cancel() {
        setPainted(null);
      },
      drop() {
        setPainted(null);
        onPaint(roomId, span.start_slot, span.duration_slots);
      },
      click() {
        onPaint(roomId, span.start_slot, span.duration_slots);
      },
    });
  }

  /** Povlači početak ili kraj događaja. Ivica staje na susednom zauzetom terminu u toj učionici. */
  function resize(pointer: ReactPointerEvent<HTMLElement>, event: Event, edge: Edge) {
    const track = tracks.current.get(event.room.id);
    if (pointer.button !== 0 || !onEventMove || !track) return;
    const others = occupancy.filter((other) => other.id !== blocker(event).id);
    const range = freeRange(takenSlots(others, event.room.id, event.day), event.start_slot, slotsPerDay);
    if (!range) return;
    let span = { start_slot: event.start_slot, duration_slots: event.duration_slots };

    trackDrag(pointer, {
      move(x) {
        const rect = track.getBoundingClientRect();
        span = resizeSpan(event, edge, Math.round(((x - rect.left) / rect.width) * slotsPerDay), range);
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

  const busyToday = drag ? [...(drag.busy.get(day) ?? [])] : [];
  const preview = drag?.target && { target: drag.target, drop: judge(drag, drag.target) };

  return (
    <div className={`day-grid${drag || painted || resized ? " dragging" : ""}`} style={{ "--slots": slotsPerDay } as CSSProperties}>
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
              {slotLabel(schedule, candidate)}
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
              <div
                className={`day-track${paintable ? " paintable" : ""}`}
                ref={(element) => {
                  if (element) tracks.current.set(room.id, element);
                  else tracks.current.delete(room.id);
                }}
                onPointerDown={paintable ? (event) => paint(event, room.id) : undefined}
              >
                {highlight}
                {/* Sati u kojima je nastavnik ili neka grupa časa koji se drži zauzeta, u svakoj učionici. */}
                {busyToday.map((busySlot) => (
                  <div key={busySlot} className="busy-band" style={{ "--slot-index": busySlot } as CSSProperties} />
                ))}
                {today
                  .filter((placement) => placement.room.id === room.id)
                  .sort((a, b) => a.start_slot - b.start_slot)
                  .map((placement) => (
                    <Bar
                      key={placement.id}
                      placement={placement}
                      schedule={schedule}
                      faded={!matches(placement, filter)}
                      dragged={drag?.placement.id === placement.id}
                      onGrab={onMove && grab}
                    />
                  ))}
                {eventsToday
                  .filter((event) => event.room.id === room.id)
                  .map((saved) => (resized?.id === saved.id ? { ...saved, ...resized } : saved))
                  .map((event) => (
                    <button
                      key={`event-${event.id}`}
                      type="button"
                      className={`bar event${event.id === NEW_EVENT_ID ? " draft" : ""}${event.id === activeEventId ? " editing" : ""}${onEventMove ? " movable" : ""}${drag?.source?.id === event.id ? " dragged" : ""}`}
                      onPointerDown={onEventMove && ((pointer) => grab(pointer, blocker(event), event))}
                      style={{ gridColumn: `${event.start_slot + 1} / span ${event.duration_slots}` }}
                      title={`${event.title || s.schedule.events.untitled} · ${eventTime(schedule, event)}`}
                      disabled={!onEventClick}
                      onClick={() => onEventClick?.(event)}
                      {...(event.id === activeEventId && { [EVENT_ANCHOR]: "" })}
                    >
                      {onEventMove && (
                        <EventHandles
                          onGrab={(pointer, edge) => resize(pointer, eventsToday.find((own) => own.id === event.id)!, edge)}
                        />
                      )}
                      <span className="bar-text">
                        <strong>{event.title || s.schedule.events.untitled}</strong>
                        <span>{s.schedule.events.event}</span>
                      </span>
                    </button>
                  ))}
                {painted?.roomId === room.id && (
                  <div
                    className="bar event draft"
                    style={{ gridColumn: `${painted.start_slot + 1} / span ${painted.duration_slots}` }}
                  >
                    <span className="bar-text">
                      <strong>{s.schedule.events.untitled}</strong>
                      <span>{eventTime(schedule, painted)}</span>
                    </span>
                  </div>
                )}
                {preview && preview.target.day === day && preview.target.roomId === room.id && (
                  <div
                    className={`day-preview ${preview.drop.kind === "move" ? (preview.drop.warning ? "warning" : "move") : "invalid"}`}
                    style={
                      { "--slot-index": preview.target.slot, "--duration": drag!.placement.duration_slots } as CSSProperties
                    }
                  >
                    {dropLabel(preview.drop) && <span>{dropLabel(preview.drop)}</span>}
                  </div>
                )}
              </div>
            </div>
          ))}
        </section>
      ))}
    </div>
  );
}

function HourItem({ placement, onCancel }: { placement: Placement; onCancel?: (placement: Placement) => void }) {
  const link = useScheduleLink();
  const color = colorStyle(colorKey(placement));
  return (
    <li>
      {onCancel && (
        <button
          type="button"
          className="hour-cancel"
          title={placement.change_id !== null ? s.schedule.makeup.remove : s.schedule.cancel.action}
          onClick={() => onCancel(placement)}
        >
          ×
        </button>
      )}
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
  onCancel,
}: {
  schedule: Schedule;
  placements: Placement[];
  rooms: Room[];
  day: number;
  slot: number;
  filter: Filter;
  onClose: () => void;
  /** Bez ovoga termin ne može da se otkaže. */
  onCancel?: (placement: Placement) => void;
}) {
  const link = useScheduleLink();
  const { shown, others, events, free, teachers, groups } = hour(placements, rooms, day, slot, filter, schedule.events);
  return (
    <aside className="hour-panel" aria-label={s.schedule.day.panel}>
      <div className="hour-panel-head">
        <h2>
          {dayName(schedule, day)} {hourRange(schedule, slot, slot + 1)}
        </h2>
        <button type="button" onClick={onClose} aria-label={s.schedule.day.close}>
          ×
        </button>
      </div>
      <p className="count">{s.schedule.day.stats(shown.length + others.length, teachers, groups)}</p>
      {shown.length === 0 && others.length === 0 && <p className="message">{s.schedule.day.noClasses}</p>}
      {events.length > 0 && (
        <>
          <h3>{s.schedule.events.inHour(events.length)}</h3>
          <ul className="hour-list">
            {events.map((event) => (
              <li key={event.id}>
                <span className="swatch event" />
                <span>
                  <strong>{event.title}</strong>
                  <br />
                  <Link to={link("ucionica", event.room.id)}>{event.room.name}</Link> · {eventTime(schedule, event)}
                </span>
              </li>
            ))}
          </ul>
        </>
      )}
      <ul className="hour-list">
        {shown.map((placement) => (
          <HourItem key={placement.id} placement={placement} onCancel={onCancel} />
        ))}
      </ul>
      {others.length > 0 && (
        <details>
          <summary>{s.schedule.day.others(others.length)}</summary>
          <ul className="hour-list">
            {others.map((placement) => (
              <HourItem key={placement.id} placement={placement} onCancel={onCancel} />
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
