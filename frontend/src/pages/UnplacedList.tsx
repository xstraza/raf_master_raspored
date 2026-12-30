import { Link } from "react-router";

import type { Unplaced } from "../api";
import { s } from "../strings";
import { useScheduleLink } from "./WeekPicker";

const t = s.schedule.unplaced;

/** Časovi koji u verziji nemaju smeštaj, sa razlogom i vezom ka rasporedu nastavnika, gde se čas smešta. */
export function UnplacedList({ unplaced }: { unplaced: Unplaced[] }) {
  const link = useScheduleLink();
  if (unplaced.length === 0) return null;
  return (
    <details className="unplaced" open>
      <summary>{t.title(unplaced.length)}</summary>
      <p className="hint">{t.hint}</p>
      <ul>
        {unplaced.map((item) => (
          <li key={item.class_session_id}>
            <strong>
              {t.item(
                item.course.name,
                s.allocations.classTypes[item.class_type].toLowerCase(),
                item.student_groups.map((group) => group.name).join(" "),
              )}
            </strong>
            {" · "}
            <Link to={link("nastavnik", item.teacher.id)}>
              {item.teacher.first_name} {item.teacher.last_name}
            </Link>
            <br />
            <span className="hint">{item.reason ?? t.noReason}</span>
          </li>
        ))}
      </ul>
    </details>
  );
}
