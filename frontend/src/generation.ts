/** Prikaz pokretanja generisanja: proteklo vreme, ishod i vrednosti forme. */
import type { AvailabilityOverview, GenerationRun } from "./api";
import { s } from "./strings";

const t = s.generation;

/** Granice vremenskog ograničenja, u sekundama. Iste proverava i server. */
export const LIMIT = { min: 10, max: 600, default: 60 };
export const MAX_SEED = 2 ** 31 - 1;

/** Pokretanje koje čeka ili traje, pa stranica treba da ga prati. */
export function isActive(run: Pick<GenerationRun, "status">): boolean {
  return run.status === "queued" || run.status === "running";
}

/** "1:05" za 65 sekundi. */
export function formatDuration(seconds: number): string {
  const whole = Math.max(0, Math.floor(seconds));
  return `${Math.floor(whole / 60)}:${String(whole % 60).padStart(2, "0")}`;
}

/** Trenutak na serveru i trenutak na satu korisnika kad je odgovor stigao. */
export type ServerClock = { serverNow: string; receivedAt: number };

/**
 * Koliko pokretanje traje ili je trajalo, u sekundama. Ništa dok nije počelo.
 * Pokretanje u toku se meri od vremena servera iz poslednjeg odgovora, a između odgovora
 * se dodaje vreme proteklo na satu korisnika. Tako pomeren sat korisnika ne menja prikaz.
 */
export function elapsedSeconds(
  run: Pick<GenerationRun, "status" | "started_at" | "finished_at">,
  clock: ServerClock,
  now: number,
): number | null {
  if (run.started_at === null) return null;
  const started = Date.parse(run.started_at);
  if (run.status === "running") {
    const sinceResponse = Math.max(0, now - clock.receivedAt);
    return Math.max(0, (Date.parse(clock.serverNow) - started + sinceResponse) / 1000);
  }
  return run.finished_at === null ? null : Math.max(0, (Date.parse(run.finished_at) - started) / 1000);
}

/** "0:42 / 1:00": proteklo vreme prema ograničenju. Dok traje, ne prelazi ograničenje. */
export function progressLabel(run: GenerationRun, clock: ServerClock, now: number): string {
  const limit = run.settings.time_limit_seconds;
  const elapsed = elapsedSeconds(run, clock, now);
  if (elapsed === null) return `${t.notStarted} / ${formatDuration(limit)}`;
  const shown = run.status === "running" ? Math.min(elapsed, limit) : elapsed;
  return `${formatDuration(shown)} / ${formatDuration(limit)}`;
}

/** Sekunde iz polja forme, ili ništa ako nisu ceo broj u dozvoljenim granicama. */
export function limitSeconds(minutes: number, seconds: number): number | null {
  if (!Number.isInteger(minutes) || !Number.isInteger(seconds) || minutes < 0 || seconds < 0 || seconds > 59) return null;
  const total = minutes * 60 + seconds;
  return total >= LIMIT.min && total <= LIMIT.max ? total : null;
}

/** Seme iz polja forme: prazno znači da ga bira server. `undefined` je neispravan unos. */
export function seedOf(text: string): number | null | undefined {
  const trimmed = text.trim();
  if (trimmed === "") return null;
  if (!/^\d+$/.test(trimmed)) return undefined;
  const seed = Number(trimmed);
  return seed <= MAX_SEED ? seed : undefined;
}

/** Kratak ishod za red tabele: ocena, broj neraspoređenih ili poruka o grešci. */
export function outcomeLabel(run: Pick<GenerationRun, "status" | "result" | "error_message">): string {
  if (run.status === "failed") return run.error_message ?? t.failedWithoutMessage;
  if (run.status !== "done" || run.result === null) return s.none;
  const score = t.score(run.result.score);
  return run.result.unplaced.length === 0 ? score : `${score} · ${t.unplaced(run.result.unplaced.length)}`;
}

/** Nastavnici čija dostupnost ne ostavlja mesta za njihove časove. Dok ih ima, server odbija generisanje. */
export function blockedTeachers(overview: Pick<AvailabilityOverview, "teachers">): string[] {
  return overview.teachers
    .filter((row) => row.findings.some((finding) => finding.level === "error"))
    .map((row) => `${row.teacher.first_name} ${row.teacher.last_name}`);
}

/** „Trenutni raspored · doradi” za pokretanje sa polaznom verzijom, ili ništa bez nje. */
export function baseLabel(settings: GenerationRun["settings"]): string | null {
  if (settings.base_version_id === null) return null;
  return t.baseOf(settings.base_version_name ?? t.deletedBase, t.modes[settings.mode].toLowerCase());
}

/**
 * Redovi poređenja sa polaznom verzijom: njena ocena i broj časova koji su ostali zaključani.
 * Prazno za pokretanje bez polazne verzije.
 */
export function comparison(result: NonNullable<GenerationRun["result"]>): string[] {
  const lines: string[] = [];
  if (result.base) {
    const score = t.baseScore(result.base.score);
    lines.push(result.base.hard_violations > 0 ? `${score} · ${t.baseHard(result.base.hard_violations)}` : score);
  }
  if (result.locked) lines.push(t.kept(result.locked));
  return lines;
}

/** Naziv vrste prekršaja za korisnika. Nepoznata vrsta se prikazuje kako je zapisana. */
export function ruleLabel(kind: string): string {
  return (t.rules as Record<string, string>)[kind] ?? kind;
}

/** Kazne po pravilu, najveća prva, sa nazivom pravila. */
export function ruleRows(result: NonNullable<GenerationRun["result"]>): { label: string; units: number; penalty: number }[] {
  return Object.entries(result.rules)
    .map(([kind, rule]) => ({ label: ruleLabel(kind), units: rule.units, penalty: rule.penalty }))
    .sort((a, b) => b.penalty - a.penalty || a.label.localeCompare(b.label));
}
