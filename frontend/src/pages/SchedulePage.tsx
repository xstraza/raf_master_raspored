import { useRef, useState, type CSSProperties, type PointerEvent as ReactPointerEvent } from "react";
import { Link, useSearchParams } from "react-router";

import { api, ApiError, type Placement, type Room, type Schedule } from "../api";
import { colorKey, colorStyle, hasYears, hue, programsIn, YEARS } from "../colors";
import { Field, FormDialog } from "../components";
import { s } from "../strings";
import { clock, slotMinute } from "../time";
import { useLoad } from "../useLoad";
import { matches, readFilter, writeFilter } from "../week";
import { semesterLabel } from "./AllocationsPage";
import { DayGrid, DayTabs, HourPanel } from "./DayView";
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
    slotStart: (slot: number) => clock(start(slot)),
    range: (placement: Placement) => {
      const end = start(placement.start_slot + placement.duration_slots);
      return `${clock(start(placement.start_slot))}–${clock(end - (end % 60))}`;
    },
  };
}

/** Da li dva časa dele nastavnika ili neku grupu, pa ne smeju da se preklope ni u kojoj učionici. */
function sharePeople(a: Placement, b: Placement): boolean {
  return (
    a.teacher.id === b.teacher.id ||
    a.student_groups.some((group) => b.student_groups.some((other) => other.id === group.id))
  );
}

/** Drugi časovi verzije koji ne smeju da se preklope sa časom koji se pomera. */
function conflictsOf(moving: Placement, placements: Placement[]): Placement[] {
  return placements.filter((other) => other.id !== moving.id && sharePeople(moving, other));
}

/** Zauzeti slotovi po danu: sve što časovi u sukobu zauzimaju. */
function busySlots(conflicts: Placement[]): Map<number, Set<number>> {
  const busy = new Map<number, Set<number>>();
  for (const other of conflicts) {
    const slots = busy.get(other.day) ?? new Set<number>();
    for (let slot = other.start_slot; slot < other.start_slot + other.duration_slots; slot++) slots.add(slot);
    busy.set(other.day, slots);
  }
  return busy;
}

type Target = { day: number; slot: number };

function fits(moving: Placement, target: Target, busy: Map<number, Set<number>>, slotsPerDay: number): boolean {
  if (target.slot < 0 || target.slot + moving.duration_slots > slotsPerDay) return false;
  const slots = busy.get(target.day);
  for (let slot = target.slot; slot < target.slot + moving.duration_slots; slot++) {
    if (slots?.has(slot)) return false;
  }
  return true;
}

/** Da li je učionica slobodna za ceo čas u novom terminu. */
function roomIsFree(roomId: number, moving: Placement, target: Target, placements: Placement[]): boolean {
  const end = target.slot + moving.duration_slots;
  return !placements.some(
    (other) =>
      other.id !== moving.id &&
      other.room.id === roomId &&
      other.day === target.day &&
      other.start_slot < end &&
      other.start_slot + other.duration_slots > target.slot,
  );
}

/** Ishod ispuštanja: čas ide u svoju učionicu, bira se druga, ili termin ne može. */
type Drop = { kind: "move" } | { kind: "chooseRoom"; rooms: Room[] } | { kind: "invalid" };

function dropAt(
  moving: Placement,
  target: Target,
  busy: Map<number, Set<number>>,
  placements: Placement[],
  rooms: Room[],
  slotsPerDay: number,
): Drop {
  if (!fits(moving, target, busy, slotsPerDay)) return { kind: "invalid" };
  if (roomIsFree(moving.room.id, moving, target, placements)) return { kind: "move" };
  const type = rooms.find((room) => room.id === moving.room.id)?.room_type ?? null;
  const free = rooms
    .filter((room) => roomIsFree(room.id, moving, target, placements))
    // Učionice istog tipa kao dosadašnja prvo.
    .sort(
      (a, b) =>
        Number(b.room_type === type) - Number(a.room_type === type) ||
        a.name.localeCompare(b.name, "sr-Latn", { numeric: true }),
    );
  return free.length > 0 ? { kind: "chooseRoom", rooms: free } : { kind: "invalid" };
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

/** Koliko piksela miš mora da se pomeri da bi klik postao prevlačenje. */
const DRAG_THRESHOLD = 4;

function Block({
  item,
  mode,
  selectedId,
  time,
  dragged,
  ghost = false,
  onGrab,
}: {
  item: Positioned;
  mode: Mode;
  selectedId: number;
  time: string;
  dragged: boolean;
  /** Čas iz drugog prikaza koji zauzima termin. */
  ghost?: boolean;
  onGrab?: (event: ReactPointerEvent<HTMLElement>, placement: Placement) => void;
}) {
  const { placement, lane, lanes } = item;
  const link = (to: Mode, id: number) => `?po=${to}&id=${id}`;
  const color = colorStyle(colorKey(placement));
  return (
    <article
      className={`block ${placement.class_type} ${ghost ? "ghost" : color.className}${onGrab && !ghost ? " movable" : ""}${dragged ? " dragged" : ""}`}
      style={
        {
          ...(ghost ? {} : color.style),
          "--start": placement.start_slot,
          "--duration": placement.duration_slots,
          left: `${(lane / lanes) * 100}%`,
          width: `${100 / lanes}%`,
        } as CSSProperties
      }
      onPointerDown={onGrab && !ghost ? (event) => onGrab(event, placement) : undefined}
    >
      <strong>{placement.course.name}</strong>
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
  shown,
  mode,
  selectedId,
  onMove,
}: {
  schedule: Schedule;
  /** Svi časovi verzije, jer zauzetost zavisi i od onih koji se ne prikazuju. */
  placements: Placement[];
  /** Sve učionice, za izbor druge kad je dosadašnja zauzeta. */
  rooms: Room[];
  shown: Placement[];
  mode: Mode;
  selectedId: number;
  /** Bez ovoga se časovi ne mogu prevlačiti. Učionice su ponuđene kad dosadašnja nije slobodna. */
  onMove?: (placement: Placement, target: Target, rooms: Room[] | null) => void;
}) {
  const slots = Array.from({ length: schedule.slots_per_day }, (_, slot) => slot);
  const { slotStart, range } = times(schedule);
  const columns = useRef(new Map<number, HTMLDivElement>());
  const [drag, setDrag] = useState<Drag | null>(null);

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

  function grab(event: ReactPointerEvent<HTMLElement>, placement: Placement) {
    if (event.button !== 0 || !onMove) return;
    const column = columns.current.get(placement.day);
    if (!column) return;
    const slotHeight = column.getBoundingClientRect().height / schedule.slots_per_day;
    const offset = event.clientY - event.currentTarget.getBoundingClientRect().top;
    // Slot časa za koji je uhvaćen, da čas ne skoči pod pokazivač svojim početkom.
    const grabbed = Math.max(0, Math.min(Math.floor(offset / slotHeight), placement.duration_slots - 1));
    const startX = event.clientX;
    const startY = event.clientY;
    const conflicts = conflictsOf(placement, placements);
    const shownIds = new Set(shown.map((item) => item.id));
    const hidden = conflicts.filter((other) => !shownIds.has(other.id));
    const busy = busySlots(conflicts);
    let current: Drag | null = null;

    function update(next: Drag | null) {
      current = next;
      setDrag(next);
    }

    function stop() {
      window.removeEventListener("pointermove", onPointerMove);
      window.removeEventListener("pointerup", onPointerUp);
      window.removeEventListener("pointercancel", cancel);
      window.removeEventListener("keydown", onKeyDown);
    }

    function cancel() {
      stop();
      update(null);
    }

    function onPointerMove(moveEvent: PointerEvent) {
      if (!current && Math.hypot(moveEvent.clientX - startX, moveEvent.clientY - startY) < DRAG_THRESHOLD) return;
      update({ placement, hidden, busy, target: targetAt(moveEvent.clientX, moveEvent.clientY, grabbed, placement.duration_slots) });
    }

    function onPointerUp() {
      stop();
      if (!current) return;
      // Posle prevlačenja klik ne sme da otvori vezu na kojoj je miš pušten.
      const swallow = (clickEvent: MouseEvent) => {
        clickEvent.preventDefault();
        clickEvent.stopPropagation();
      };
      window.addEventListener("click", swallow, { capture: true, once: true });
      setTimeout(() => window.removeEventListener("click", swallow, { capture: true }), 0);

      const { target } = current;
      update(null);
      const moved = target && (target.day !== placement.day || target.slot !== placement.start_slot);
      if (!moved) return;
      const drop = dropAt(placement, target, busy, placements, rooms, schedule.slots_per_day);
      if (drop.kind === "move") onMove?.(placement, target, null);
      if (drop.kind === "chooseRoom") onMove?.(placement, target, drop.rooms);
    }

    function onKeyDown(keyEvent: KeyboardEvent) {
      if (keyEvent.key === "Escape") cancel();
    }

    window.addEventListener("pointermove", onPointerMove);
    window.addEventListener("pointerup", onPointerUp);
    window.addEventListener("pointercancel", cancel);
    window.addEventListener("keydown", onKeyDown);
  }

  return (
    <div
      className={`schedule${drag ? " dragging" : ""}`}
      style={{ gridTemplateColumns: `3.5rem repeat(${schedule.days.length}, minmax(0, 1fr))` }}
    >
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
        <div
          key={day}
          ref={(element) => {
            if (element) columns.current.set(day, element);
            else columns.current.delete(day);
          }}
          className="schedule-column"
          style={{ height: `calc(${slots.length} * var(--slot))` }}
        >
          {layout([...shown, ...(drag?.hidden ?? [])].filter((placement) => placement.day === day)).map((item) => (
            <Block
              key={item.placement.id}
              item={item}
              mode={mode}
              selectedId={selectedId}
              time={range(item.placement)}
              dragged={drag?.placement.id === item.placement.id}
              ghost={drag?.hidden.includes(item.placement) ?? false}
              onGrab={onMove && grab}
            />
          ))}
          {drag?.target?.day === day && (
            <div
              className={`drop-preview ${dropAt(drag.placement, drag.target, drag.busy, placements, rooms, schedule.slots_per_day).kind}`}
              style={{ "--start": drag.target.slot, "--duration": drag.placement.duration_slots } as CSSProperties}
            />
          )}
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
  const rooms = useLoad(api.rooms, []);
  const [params, setParams] = useSearchParams();
  // Pomereni časovi, preko onoga što je učitano. Odgovor servera zamenjuje pretpostavku.
  const [moved, setMoved] = useState<Record<number, Placement>>({});
  // Termin u kom je bio poslednji pomeren čas, za poništavanje.
  const [lastMove, setLastMove] = useState<Placement | null>(null);
  const [moveError, setMoveError] = useState<string | null>(null);

  // Ispuštanje koje čeka izbor učionice.
  const [roomChoice, setRoomChoice] = useState<{ placement: Placement; target: Target; rooms: Room[] } | null>(null);
  const [chosenRoom, setChosenRoom] = useState(0);

  /** Pomera čas odmah, pa ga vraća ako server odbije. Vraća poruku greške, ili ništa ako je sačuvano. */
  async function move(placement: Placement, target: Target, room = placement.room): Promise<string | null> {
    setMoved((previous) => ({
      ...previous,
      [placement.id]: { ...placement, day: target.day, start_slot: target.slot, room },
    }));
    try {
      const saved = await api.movePlacement(placement.id, target.day, target.slot, room.id);
      setMoved((previous) => ({ ...previous, [saved.id]: saved }));
      return null;
    } catch (error) {
      setMoved((previous) => ({ ...previous, [placement.id]: placement }));
      return error instanceof ApiError && error.message ? error.message : s.schedule.moveError;
    }
  }

  async function moveAndRemember(placement: Placement, target: Target, rooms: Room[] | null) {
    setMoveError(null);
    if (rooms) {
      setChosenRoom(rooms[0].id);
      setRoomChoice({ placement, target, rooms });
      return;
    }
    const error = await move(placement, target);
    if (error) setMoveError(error);
    else setLastMove(placement);
  }

  async function moveToChosenRoom() {
    if (!roomChoice) return;
    const room = roomChoice.rooms.find((candidate) => candidate.id === chosenRoom)!;
    const error = await move(roomChoice.placement, roomChoice.target, { id: room.id, name: room.name });
    // Dijalog ostaje otvoren i prikazuje razlog.
    if (error) throw new ApiError(409, error, false);
    setLastMove(roomChoice.placement);
    setRoomChoice(null);
  }

  async function undo() {
    if (!lastMove) return;
    setMoveError(null);
    const current = moved[lastMove.id] ?? lastMove;
    const error = await move(current, { day: lastMove.day, slot: lastMove.start_slot }, lastMove.room);
    if (error) setMoveError(error);
    else setLastMove(null);
  }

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

  const view: View = VIEWS.find((candidate) => candidate === params.get("po")) ?? "grupa";
  const placements = schedule.data.placements.map((placement) => moved[placement.id] ?? placement);
  const viewSwitch = (
    <Field label={s.schedule.viewBy}>
      <div className="segmented">
        {VIEWS.map((candidate) => (
          <button
            key={candidate}
            type="button"
            className={candidate === view ? "primary" : undefined}
            onClick={() => setParams({ po: candidate })}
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
        <div className="filters">
          {viewSwitch}
          <Field label={s.schedule.day.show}>
            <DayTabs schedule={schedule.data} day={day} onSelect={(nextDay) => open(nextDay, nextDay === null ? null : slot)} />
          </Field>
        </div>
        <FilterChips placements={placements} filter={filter} onChange={(next) => setParams(writeFilter(params, next))} />
        <p className="count">
          {s.schedule.summary(
            schedule.data.version.name,
            semesterLabel(semester),
            placements.filter((placement) => matches(placement, filter)).length,
          )}
        </p>
        <p className="message">{day === null ? s.schedule.week.hint : s.schedule.day.hint}</p>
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
            />
            {slot !== null && (
              <HourPanel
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
      </>
    );
  }

  const mode: Mode = view;
  const choices = options(placements, mode);
  // U prikazu po učionici se ne pomera: tamo bi se pomeranje svodilo na promenu učionice.
  const movable = mode !== "ucionica";
  const requested = Number(params.get("id"));
  const selectedId = choices.some((choice) => choice.id === requested) ? requested : (choices[0]?.id ?? 0);
  const shown = placements.filter((placement) =>
    subjects(placement, mode).some((option) => option.id === selectedId),
  );

  return (
    <>
      <h1>{s.schedule.title}</h1>
      <div className="filters">
        {viewSwitch}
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
      {movable && <p className="message">{s.schedule.dragHint}</p>}
      <Legend placements={placements} />
      {(moveError || lastMove) && (
        <div className="move-bar">
          {moveError && <p className="message error">{moveError}</p>}
          {lastMove && (
            <button type="button" onClick={undo}>
              {s.schedule.undo(lastMove.course.name)}
            </button>
          )}
        </div>
      )}
      <Grid
        schedule={schedule.data}
        placements={placements}
        rooms={rooms.data ?? []}
        shown={shown}
        mode={mode}
        selectedId={selectedId}
        onMove={movable ? moveAndRemember : undefined}
      />
      {roomChoice && (
        <FormDialog title={s.schedule.chooseRoom} onSave={moveToChosenRoom} onClose={() => setRoomChoice(null)}>
          <p className="wide">{s.schedule.roomTaken(roomChoice.placement.course.name, roomChoice.placement.room.name)}</p>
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
