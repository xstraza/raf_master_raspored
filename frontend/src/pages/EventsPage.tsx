import { useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router";

import { api, type Event } from "../api";
import { DeleteDialog, Field, numberOrNull } from "../components";
import { formatDate, isDate, today } from "../dates";
import { eventLink, filterEvents, type EventFilter } from "../events";
import { s } from "../strings";
import { useLoad } from "../useLoad";
import { eventTime } from "./Events";

/**
 * Filteri iz adrese, da veza iz rasporeda može da otvori događaje jedne nedelje.
 * Bez parametra „od” se prikazuju događaji od danas, a prazan „od” znači od početka semestra.
 */
function readFilter(params: URLSearchParams): EventFilter {
  const date = (name: string) => (isDate(params.get(name)) ? params.get(name) : null);
  return {
    from: params.has("od") ? date("od") : today(),
    to: date("do"),
    roomId: numberOrNull(params.get("ucionica") ?? ""),
  };
}

/** Svi događaji semestra. Menjaju se u rasporedu, a odavde se otvaraju i brišu. */
export default function EventsPage() {
  const semesters = useLoad(api.semesters, []);
  const semester = semesters.data?.[0] ?? null;
  const started = semester !== null && semester.start_date !== null;
  // Tipska nedelja se učitava zbog mreže termina, iz koje se računa vreme.
  const loaded = useLoad(
    () =>
      semester === null || !started
        ? Promise.resolve(null)
        : Promise.all([api.schedule(semester.id), api.events(semester.id)]),
    [semester?.id, started],
  );
  const rooms = useLoad(api.rooms, []);
  const [params, setParams] = useSearchParams();
  const navigate = useNavigate();
  const [deleting, setDeleting] = useState<Event | null>(null);
  const filter = readFilter(params);

  function set(name: string, value: string) {
    const next = new URLSearchParams(params);
    // „Od” ostaje u adresi i kad je prazan, da ne bi opet značio današnji dan.
    if (value === "" && name !== "od") next.delete(name);
    else next.set(name, value);
    setParams(next, { replace: true });
  }

  const heading = <h1>{s.events.title}</h1>;
  if (semesters.failed || loaded.failed) {
    return (
      <>
        {heading}
        <p className="message error">{s.loadError}</p>
      </>
    );
  }
  if (semesters.data !== null && !started) {
    return (
      <>
        {heading}
        <p className="message">{s.events.notStarted}</p>
      </>
    );
  }
  if (!loaded.data || !semester) {
    return (
      <>
        {heading}
        <p className="message">{s.loading}</p>
      </>
    );
  }

  const [schedule, events] = loaded.data;
  const shown = filterEvents(events, filter);

  return (
    <>
      {heading}
      <p className="message">{s.events.hint}</p>
      <div className="filters">
        <Field label={s.events.from}>
          <input
            type="date"
            min={semester.start_date ?? undefined}
            max={semester.end_date ?? undefined}
            value={filter.from ?? ""}
            onChange={(change) => set("od", change.target.value)}
          />
        </Field>
        <Field label={s.events.to}>
          <input
            type="date"
            min={semester.start_date ?? undefined}
            max={semester.end_date ?? undefined}
            value={filter.to ?? ""}
            onChange={(change) => set("do", change.target.value)}
          />
        </Field>
        <Field label={s.events.room}>
          <select value={filter.roomId ?? ""} onChange={(change) => set("ucionica", change.target.value)}>
            <option value="">{s.all}</option>
            {[...(rooms.data ?? [])]
              .sort((a, b) => a.name.localeCompare(b.name, "sr-Latn", { numeric: true }))
              .map((room) => (
                <option key={room.id} value={room.id}>
                  {room.name}
                </option>
              ))}
          </select>
        </Field>
      </div>
      {events.length === 0 ? (
        <p className="message">{s.events.empty}</p>
      ) : shown.length === 0 ? (
        <p className="message">{s.noResults}</p>
      ) : (
        <div className={loaded.loading ? "stale" : undefined}>
          <p className="count">{s.shown(shown.length)}</p>
          <table className="event-table">
            <thead>
              <tr>
                <th>{s.events.name}</th>
                <th>{s.events.when}</th>
                <th>{s.events.room}</th>
                <th />
              </tr>
            </thead>
            <tbody>
              {shown.map((event) => (
                <tr key={event.id} title={s.events.open} onClick={() => navigate(eventLink(event))}>
                  <td>
                    <Link to={eventLink(event)} onClick={(click) => click.stopPropagation()}>
                      {event.title}
                    </Link>
                  </td>
                  <td>
                    {s.schedule.days[event.day]} {formatDate(event.date)} · {eventTime(schedule, event)}
                  </td>
                  <td>{event.room.name}</td>
                  <td className="row-actions">
                    <button
                      type="button"
                      onClick={(click) => {
                        click.stopPropagation();
                        setDeleting(event);
                      }}
                    >
                      {s.delete}
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {deleting && (
        <DeleteDialog
          question={s.schedule.events.confirmDelete(deleting.title)}
          onDelete={async () => {
            await api.deleteEvent(deleting.id);
            setDeleting(null);
            loaded.reload();
          }}
          onClose={() => setDeleting(null)}
        />
      )}
    </>
  );
}
