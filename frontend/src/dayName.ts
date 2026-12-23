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

/** Dan izabrane nedelje u kom nema nastave, jer je pre prvog ili posle poslednjeg dana semestra. */
export function isClosed(schedule: Schedule, day: number): boolean {
  return weekDay(schedule, day)?.in_semester === false;
}
