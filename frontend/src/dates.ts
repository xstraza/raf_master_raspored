/** Datumi su u obliku "2026-10-05", kako ih šalje server. Računa se u UTC, da letnje vreme ne pomeri dan. */

const DAY_MS = 86_400_000;
const toMs = (date: string) => Date.parse(`${date}T00:00:00Z`);
const fromMs = (ms: number) => new Date(ms).toISOString().slice(0, 10);

export function isDate(value: string | null): value is string {
  return value !== null && /^\d{4}-\d{2}-\d{2}$/.test(value) && !Number.isNaN(toMs(value)) && fromMs(toMs(value)) === value;
}

export function addDays(date: string, days: number): string {
  return fromMs(toMs(date) + days * DAY_MS);
}

/** Ponedeljak nedelje u kojoj je dan. */
export function mondayOf(date: string): string {
  return addDays(date, -weekdayOf(date));
}

/** Dan u nedelji, 0 je ponedeljak. */
export function weekdayOf(date: string): number {
  return (new Date(toMs(date)).getUTCDay() + 6) % 7;
}

/** Današnji datum po satu korisnika. */
export function today(now = new Date()): string {
  const pad = (value: number) => String(value).padStart(2, "0");
  return `${now.getFullYear()}-${pad(now.getMonth() + 1)}-${pad(now.getDate())}`;
}

/** Nastavne nedelje semestra: prva je ona u kojoj je prvi dan nastave, poslednja ona u kojoj je poslednji. */
export function teachingWeeks(startDate: string, endDate: string): { first: string; last: string; count: number } {
  const first = mondayOf(startDate);
  const last = mondayOf(endDate);
  return { first, last, count: (toMs(last) - toMs(first)) / (7 * DAY_MS) + 1 };
}

/** Nastavna nedelja u kojoj je dan. Dan pre semestra daje prvu, a dan posle semestra poslednju nedelju. */
export function teachingWeekOf(date: string, startDate: string, endDate: string): string {
  const { first, last } = teachingWeeks(startDate, endDate);
  const monday = mondayOf(date);
  if (monday < first) return first;
  return monday > last ? last : monday;
}

/** Redni broj nastavne nedelje, od 1. */
export function weekNumber(startDate: string, monday: string): number {
  return (toMs(monday) - toMs(mondayOf(startDate))) / (7 * DAY_MS) + 1;
}

/** "2026-10-05" → "5. 10. 2026." */
export function formatDate(date: string): string {
  const [year, month, day] = date.split("-").map(Number);
  return `${day}. ${month}. ${year}.`;
}

/** "2026-10-05" → "5. 10." */
export function formatDay(date: string): string {
  const [, month, day] = date.split("-").map(Number);
  return `${day}. ${month}.`;
}

/** Nedelja od ponedeljka do nedelje: "5. 10. – 11. 10. 2026." */
export function formatWeek(monday: string): string {
  return `${formatDay(monday)} – ${formatDate(addDays(monday, 6))}`;
}
