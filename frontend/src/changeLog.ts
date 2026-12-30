/** Čitljiv prikaz zapisa evidencije izmena. */
import type { ChangeLog, Schedule } from "./api";
import { formatDate } from "./dates";
import { s } from "./strings";
import { clock, slotMinute } from "./time";

type Grid = Pick<Schedule, "first_slot_start" | "slot_minutes">;

/** Ono što zapis ne nosi, a treba za prikaz: nazivi učionica i mreža termina semestra zapisa. */
export type LogContext = { rooms: Map<number, string>; grid: Grid | null };

const t = s.changeLog;
const labels: Record<string, string> = t.fields;
const DATES = new Set(["date", "original_date", "week_start", "from_date", "to_date", "start_date", "end_date"]);
/** Identifikatori koji čitaocu ništa ne znače. Čas i semestar su već u zapisu. */
const HIDDEN = new Set(["class_session_id", "semester_id", "from_semester_id", "generation_run_id"]);

/** "Nastavnik: izmena". Nepoznata vrsta se prikazuje kako je zapisana. */
export function kindLabel(log: Pick<ChangeLog, "entity" | "action">): string {
  const entity = (t.entities as Record<string, string>)[log.entity] ?? log.entity;
  const action = (t.actions as Record<string, string>)[log.action] ?? log.action;
  return `${entity}: ${action}`;
}

/** "24. 12. 2026. 09:05", po lokalnom vremenu. */
export function formatMoment(at: string): string {
  const moment = new Date(at);
  const date = `${moment.getDate()}. ${moment.getMonth() + 1}. ${moment.getFullYear()}.`;
  return `${date} ${clock(moment.getHours() * 60 + moment.getMinutes())}`;
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function formatValue(key: string, value: unknown, context: LogContext, entity = ""): string {
  if (value === null || value === undefined || value === "") return t.noValue;
  if (typeof value === "boolean") return value ? t.yes : t.no;
  if (Array.isArray(value)) return value.length === 0 ? t.noValue : value.join(", ");
  if (isRecord(value)) {
    return Object.entries(value)
      .filter(([nested]) => !HIDDEN.has(nested))
      .map(([nested, item]) => formatValue(nested, item, context))
      .join(", ");
  }
  if (typeof value === "number") {
    if (key === "day") return s.schedule.days[value] ?? String(value);
    if (key === "start_slot") return context.grid ? clock(slotMinute(context.grid, value)) : t.slot(value + 1);
    if (key === "duration_slots") return t.hours(value);
    if (key === "room_id") return context.rooms.get(value) ?? t.unknownRoom(value);
    return String(value);
  }
  if (typeof value === "string") {
    if (DATES.has(key)) return formatDate(value);
    if (key === "mode" && value in s.generation.modes) return s.generation.modes[value as keyof typeof s.generation.modes];
    if (key === "status" && value in s.generation.statuses) return s.generation.statuses[value as keyof typeof s.generation.statuses];
    if (key === "title" && entity === "teacher" && value in s.teachers.titles) return s.teachers.titles[value as keyof typeof s.teachers.titles];
  }
  return String(value);
}

/** Isti ključ kod događaja znači naziv, a kod nastavnika zvanje. */
function label(key: string, entity: string): string {
  if (entity === "event" && key === "title") return t.fields.name;
  return labels[key] ?? key;
}

/**
 * Redovi opisa: "Polje: staro → novo" za izmenu, "Polje: vrednost" za unos i brisanje.
 * Polja koja se nisu promenila i prazna polja se ne prikazuju.
 */
export function describe(log: Pick<ChangeLog, "entity" | "details">, context: LogContext): string[] {
  const { from, to, ...rest } = log.details;
  const lines: string[] = [];

  // Kod nadoknade jedna strana može da bude prazna: tada se sva polja druge strane vide kao promena.
  if (isRecord(from) || isRecord(to)) {
    const before = isRecord(from) ? from : {};
    const after = isRecord(to) ? to : {};
    for (const key of new Set([...Object.keys(before), ...Object.keys(after)])) {
      if (HIDDEN.has(key)) continue;
      const [old, current] = [formatValue(key, before[key], context, log.entity), formatValue(key, after[key], context, log.entity)];
      if (old !== current) lines.push(`${label(key, log.entity)}: ${old} ${t.arrow} ${current}`);
    }
  }

  for (const [key, value] of Object.entries(rest)) {
    if (HIDDEN.has(key)) continue;
    if (key === "email_changed") {
      if (value === true) lines.push(t.emailChanged);
      continue;
    }
    if (value === null || value === "" || (Array.isArray(value) && value.length === 0)) continue;
    lines.push(`${label(key, log.entity)}: ${formatValue(key, value, context, log.entity)}`);
  }
  return lines;
}
