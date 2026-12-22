import { useSearchParams } from "react-router";

import { addDays, formatWeek, isDate, teachingWeekOf, teachingWeeks, today, weekNumber } from "../dates";
import { s } from "../strings";

/** Parametar adrese u kom je izabrana nedelja: ponedeljak te nedelje, ili "tipska". Bez njega je to tekuća nedelja. */
export const WEEK_PARAM = "nedelja";
const TYPICAL = "tipska";

/**
 * Nedelja koju adresa traži, za pokrenut semestar: ponedeljak nastavne nedelje, ili
 * ništa za tipsku nedelju. Datum van semestra daje najbližu nastavnu nedelju.
 */
export function selectedWeek(params: URLSearchParams, startDate: string, endDate: string): string | null {
  const value = params.get(WEEK_PARAM);
  if (value === TYPICAL) return null;
  return teachingWeekOf(isDate(value) ? value : today(), startDate, endDate);
}

/** Veza ka drugom prikazu rasporeda koja zadržava izabranu nedelju. */
export function useScheduleLink(): (view: "grupa" | "nastavnik" | "ucionica", id: number) => string {
  const [params] = useSearchParams();
  const week = params.get(WEEK_PARAM);
  return (view, id) => `?po=${view}&id=${id}${week ? `&${WEEK_PARAM}=${week}` : ""}`;
}

/** Izbor nedelje pokrenutog semestra: prethodna, naredna, tekuća, ili tipska nedelja bez datuma. */
export function WeekPicker({
  startDate,
  endDate,
  week,
  onChange,
}: {
  startDate: string;
  endDate: string;
  /** Ponedeljak izabrane nedelje, ili ništa za tipsku nedelju. */
  week: string | null;
  /** Vrednost parametra adrese, ili ništa za tekuću nedelju. */
  onChange: (value: string | null) => void;
}) {
  const { first, last, count } = teachingWeeks(startDate, endDate);
  const current = teachingWeekOf(today(), startDate, endDate);
  const select = (monday: string) => onChange(monday === current ? null : monday);
  return (
    <div className="week-picker">
      <div className="segmented">
        <button
          type="button"
          aria-label={s.schedule.weeks.previous}
          title={s.schedule.weeks.previous}
          disabled={week === null || week <= first}
          onClick={() => week && select(addDays(week, -7))}
        >
          ‹
        </button>
        <button type="button" className={week === current ? "primary" : undefined} onClick={() => onChange(null)}>
          {s.schedule.weeks.current}
        </button>
        <button
          type="button"
          aria-label={s.schedule.weeks.next}
          title={s.schedule.weeks.next}
          disabled={week === null || week >= last}
          onClick={() => week && select(addDays(week, 7))}
        >
          ›
        </button>
        <button type="button" className={week === null ? "primary" : undefined} onClick={() => onChange(TYPICAL)}>
          {s.schedule.weeks.typical}
        </button>
      </div>
      <span className="week-picker-label">
        {week === null
          ? s.schedule.weeks.typicalHint
          : s.schedule.weeks.label(weekNumber(startDate, week), count, formatWeek(week))}
      </span>
    </div>
  );
}
