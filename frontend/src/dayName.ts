import type { Schedule } from "./api";
import { formatDay } from "./dates";
import { s } from "./strings";

/** Dan izabrane nedelje, ili ništa u tipskoj nedelji. */
export function weekDay(schedule: Schedule, day: number) {
  return schedule.week?.days.find((candidate) => candidate.day === day) ?? null;
}

/** "Ponedeljak" u tipskoj nedelji, "Ponedeljak 5. 10." u izabranoj. */
export function dayName(schedule: Schedule, day: number): string {
  const dated = weekDay(schedule, day);
  return dated ? `${s.schedule.days[day]} ${formatDay(dated.date)}` : s.schedule.days[day];
}

/** Zašto u danu izabrane nedelje nema nastave: naziv neradnog perioda, ili to što je dan van semestra. Inače ništa. */
export function closedLabel(schedule: Schedule, day: number): string | null {
  const dated = weekDay(schedule, day);
  if (!dated) return null;
  if (!dated.in_semester) return s.schedule.weeks.closed;
  return dated.non_teaching;
}

/** Dan izabrane nedelje koji je pre prvog ili posle poslednjeg dana nastave. Tamo ne može ni nadoknada. */
export function isOutside(schedule: Schedule, day: number): boolean {
  return weekDay(schedule, day)?.in_semester === false;
}

/** Dan izabrane nedelje u kom nema redovne nastave. */
export function isClosed(schedule: Schedule, day: number): boolean {
  return closedLabel(schedule, day) !== null;
}
