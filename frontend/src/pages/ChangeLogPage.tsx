import { useEffect, useRef, useState } from "react";

import { api, type ChangeLog } from "../api";
import { describe, formatMoment, kindLabel, type LogContext } from "../changeLog";
import { Field, numberOrNull } from "../components";
import { s } from "../strings";
import { useLoad } from "../useLoad";

const PAGE = 100;
const t = s.changeLog;

/** Evidencija izmena: ko je, kada i šta promenio. Samo za čitanje. */
export default function ChangeLogPage() {
  const semesters = useLoad(api.semesters, []);
  const rooms = useLoad(api.rooms, []);
  // Mreža termina svakog semestra, iz koje se računa vreme početka.
  const grids = useLoad(
    () => Promise.all((semesters.data ?? []).map((semester) => api.schedule(semester.id))),
    [semesters.data],
  );
  const [semesterId, setSemesterId] = useState<number | null>(null);
  const [entity, setEntity] = useState("");
  const [logs, setLogs] = useState<ChangeLog[] | null>(null);
  const [more, setMore] = useState(false);
  const [failed, setFailed] = useState(false);
  const [loading, setLoading] = useState(false);
  // Odgovor na stariji zahtev se odbacuje kad se filter u međuvremenu promeni.
  const request = useRef(0);

  async function load(before: number | null, shown: ChangeLog[]) {
    const current = ++request.current;
    setLoading(true);
    setFailed(false);
    try {
      const page = await api.changeLogs({ semester_id: semesterId, entity, before, limit: PAGE });
      if (current !== request.current) return;
      setLogs([...shown, ...page]);
      setMore(page.length === PAGE);
    } catch {
      if (current === request.current) setFailed(true);
    } finally {
      if (current === request.current) setLoading(false);
    }
  }

  useEffect(() => {
    void load(null, []);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [semesterId, entity]);

  function contextOf(log: ChangeLog): LogContext {
    const index = (semesters.data ?? []).findIndex(
      (semester) => semester.academic_year === log.academic_year && semester.term === log.term,
    );
    return {
      rooms: new Map((rooms.data ?? []).map((room) => [room.id, room.name])),
      grid: grids.data?.[index] ?? null,
    };
  }

  return (
    <>
      <h1>{t.title}</h1>
      <p className="message">{t.hint}</p>
      <div className="filters">
        <Field label={t.semester}>
          <select value={semesterId ?? ""} onChange={(change) => setSemesterId(numberOrNull(change.target.value))}>
            <option value="">{s.all}</option>
            {(semesters.data ?? []).map((semester) => (
              <option key={semester.id} value={semester.id}>
                {semester.academic_year} {s.allocations.terms[semester.term]}
              </option>
            ))}
          </select>
        </Field>
        <Field label={t.kind}>
          <select value={entity} onChange={(change) => setEntity(change.target.value)}>
            <option value="">{s.all}</option>
            {Object.entries(t.entities).map(([value, label]) => (
              <option key={value} value={value}>
                {label}
              </option>
            ))}
          </select>
        </Field>
      </div>
      {failed ? (
        <p className="message error">{s.loadError}</p>
      ) : logs === null ? (
        <p className="message">{s.loading}</p>
      ) : logs.length === 0 ? (
        <p className="message">{t.empty}</p>
      ) : (
        <div className={loading ? "stale" : undefined}>
          <p className="count">{s.shown(logs.length)}</p>
          <table className="change-log">
            <thead>
              <tr>
                <th>{t.at}</th>
                <th>{t.user}</th>
                <th>{t.change}</th>
                <th>{t.subject}</th>
                <th>{t.details}</th>
              </tr>
            </thead>
            <tbody>
              {logs.map((log) => (
                <tr key={log.id}>
                  <td className="moment">{formatMoment(log.at)}</td>
                  <td>{log.user ?? t.noUser}</td>
                  <td>{kindLabel(log)}</td>
                  <td>
                    {log.subject}
                    {log.academic_year !== null && log.term !== null && (
                      <span className="log-semester">
                        {log.academic_year} {s.allocations.terms[log.term]}
                      </span>
                    )}
                  </td>
                  <td>
                    {describe(log, contextOf(log)).map((line, index) => (
                      <div key={index}>{line}</div>
                    ))}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
          {more && (
            <button type="button" disabled={loading} onClick={() => load(logs[logs.length - 1].id, logs)}>
              {t.older}
            </button>
          )}
        </div>
      )}
    </>
  );
}
