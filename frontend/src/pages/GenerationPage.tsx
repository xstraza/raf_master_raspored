import { useEffect, useState } from "react";
import { Link, useSearchParams } from "react-router";

import { api, ApiError, type GenerationMode, type GenerationRun, type Semester } from "../api";
import { formatMoment } from "../changeLog";
import { Field } from "../components";
import {
  baseLabel,
  blockedTeachers,
  comparison,
  isActive,
  LIMIT,
  limitSeconds,
  outcomeLabel,
  progressLabel,
  ruleRows,
  seedOf,
  type ServerClock,
} from "../generation";
import { s } from "../strings";
import { useLoad } from "../useLoad";
import { VERSION_PARAM, versionLabel } from "../versions";

const t = s.generation;
/** Koliko često se spisak čita dok neko pokretanje čeka ili traje, u milisekundama. */
const POLL_MS = 2000;

function StartForm({ semester, onStarted }: { semester: Semester; onStarted: () => void }) {
  const [minutes, setMinutes] = useState(Math.floor(LIMIT.default / 60));
  const [seconds, setSeconds] = useState(LIMIT.default % 60);
  const [seedText, setSeedText] = useState("");
  const versions = useLoad(() => api.scheduleVersions(semester.id), [semester.id]);
  // Stranica „Raspored” šalje ovamo sa izabranom verzijom u adresi.
  const [params] = useSearchParams();
  const [chosenBase, setChosenBase] = useState<string>(params.get(VERSION_PARAM) ?? "");
  const [mode, setMode] = useState<GenerationMode>("scratch");
  // Izbor važi samo ako je to verzija ovog semestra.
  const base = versions.data?.find((version) => String(version.id) === chosenBase) ?? null;
  // Provera izvodljivosti: dok neki nastavnik ima grešku, server odbija zahtev.
  const availability = useLoad(() => api.availability(semester.id), [semester.id]);
  const blocked = availability.data ? blockedTeachers(availability.data) : [];
  const [sending, setSending] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const limit = limitSeconds(minutes, seconds);
  const seed = seedOf(seedText);
  const started = semester.start_date !== null;

  async function start(event: React.FormEvent) {
    event.preventDefault();
    if (limit === null || seed === undefined) return;
    setSending(true);
    setError(null);
    try {
      await api.requestGeneration(semester.id, {
        time_limit_seconds: limit,
        ...(seed === null ? {} : { seed }),
        ...(base === null ? {} : { base_version_id: base.id, mode }),
      });
      onStarted();
    } catch (caught) {
      setError(caught instanceof ApiError && caught.message ? caught.message : t.startError);
    } finally {
      setSending(false);
    }
  }

  if (started) return <p className="message warning">{t.started}</p>;
  return (
    <form className="generation-form" onSubmit={start}>
      <div className="filters">
        <Field label={t.base}>
          <select value={base === null ? "" : String(base.id)} onChange={(event) => setChosenBase(event.target.value)}>
            <option value="">{t.noBase}</option>
            {(versions.data ?? []).map((version) => (
              <option key={version.id} value={version.id}>
                {versionLabel(version)}
              </option>
            ))}
          </select>
        </Field>
        {base !== null && (
          <Field label={t.mode}>
            <select value={mode} onChange={(event) => setMode(event.target.value as GenerationMode)}>
              <option value="scratch">{t.modes.scratch}</option>
              <option value="improve">{t.modes.improve}</option>
            </select>
          </Field>
        )}
        <Field label={t.limit}>
          <span className="duration">
            <input
              type="number"
              aria-label={t.minutes}
              min={0}
              max={LIMIT.max / 60}
              value={Number.isNaN(minutes) ? "" : minutes}
              onChange={(event) => setMinutes(event.target.valueAsNumber)}
            />
            {t.minutes}
            <input
              type="number"
              aria-label={t.seconds}
              min={0}
              max={59}
              value={Number.isNaN(seconds) ? "" : seconds}
              onChange={(event) => setSeconds(event.target.valueAsNumber)}
            />
            {t.seconds}
          </span>
        </Field>
        <button
          type="submit"
          className="primary"
          disabled={sending || limit === null || seed === undefined || blocked.length > 0}
        >
          {t.start}
        </button>
      </div>
      <p className="hint">{base === null ? t.noBaseHint : t.modeHints[mode]}</p>
      <p className="hint">{t.limitHint}</p>
      <details>
        <summary>{t.advanced}</summary>
        <Field label={t.seed}>
          <input
            type="text"
            inputMode="numeric"
            value={seedText}
            aria-invalid={seed === undefined}
            onChange={(event) => setSeedText(event.target.value)}
          />
        </Field>
        <p className="hint">{t.seedHint}</p>
      </details>
      {blocked.length > 0 && (
        <p className="message error">
          {t.blocked(blocked.join(", "))} <Link to="/dostupnost">{t.fixAvailability}</Link>
        </p>
      )}
      {error && <p className="message error">{error}</p>}
    </form>
  );
}

/** Ishod završenog pokretanja: veza ka verziji, kazne po pravilu i neraspoređeni časovi. */
function Outcome({ run }: { run: GenerationRun }) {
  const summary = outcomeLabel(run);
  if (run.status !== "done" || run.result === null) {
    return <span className={run.status === "failed" ? "message error" : undefined}>{summary}</span>;
  }
  const { result } = run;
  return (
    <>
      <div>{summary}</div>
      {run.schedule_version ? (
        <Link to={`/raspored?${VERSION_PARAM}=${run.schedule_version.id}`}>{t.open(run.schedule_version.name)}</Link>
      ) : (
        <span className="hint">{t.versionDeleted}</span>
      )}
      {comparison(result).map((line) => (
        <div key={line} className="hint">
          {line}
        </div>
      ))}
      {result.unplaced.length > 0 && (
        <details>
          <summary>{t.unplacedTitle(result.unplaced.length)}</summary>
          <ul>
            {result.unplaced.map((item) => (
              <li key={item.class_session_id}>
                {item.name}: {item.reason}
              </li>
            ))}
          </ul>
        </details>
      )}
      {Object.keys(result.rules).length > 0 && (
        <details>
          <summary>{t.byRule}</summary>
          <table className="generation-rules">
            <thead>
              <tr>
                <th>{t.rule}</th>
                <th className="number">{t.units}</th>
                <th className="number">{t.penalty}</th>
              </tr>
            </thead>
            <tbody>
              {ruleRows(result).map((row) => (
                <tr key={row.label}>
                  <td>{row.label}</td>
                  <td className="number">{row.units}</td>
                  <td className="number">{row.penalty}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </details>
      )}
    </>
  );
}

/** Pokretanje generisanja i pregled pokretanja semestra. */
export default function GenerationPage() {
  const semesters = useLoad(api.semesters, []);
  // Najnoviji semestar je prvi u spisku.
  const semester = semesters.data?.[0] ?? null;
  // Uz odgovor se pamti kad je stigao, da se proteklo vreme meri od vremena servera.
  const runs = useLoad(
    () =>
      semester === null
        ? Promise.resolve(null)
        : api.generationRuns(semester.id).then((data) => ({ ...data, receivedAt: Date.now() })),
    [semester?.id],
  );
  const [now, setNow] = useState(() => Date.now());
  const [cancelError, setCancelError] = useState<string | null>(null);
  const active = runs.data?.runs.some(isActive) ?? false;
  const { reload } = runs;

  // Dok neko pokretanje čeka ili traje, spisak se čita ponovo, a sat otkucava svake sekunde.
  useEffect(() => {
    if (!active) return;
    const poll = setInterval(reload, POLL_MS);
    const tick = setInterval(() => setNow(Date.now()), 1000);
    return () => {
      clearInterval(poll);
      clearInterval(tick);
    };
  }, [active, reload]);

  async function cancel(run: GenerationRun) {
    setCancelError(null);
    try {
      await api.cancelGeneration(run.id);
    } catch (caught) {
      setCancelError(caught instanceof ApiError && caught.message ? caught.message : t.cancelError);
    }
    reload();
  }

  const clock: ServerClock | null = runs.data && { serverNow: runs.data.now, receivedAt: runs.data.receivedAt };
  return (
    <>
      <h1>{t.title}</h1>
      <p className="message">{t.hint}</p>
      {(semesters.failed || runs.failed) && <p className="message error">{s.loadError}</p>}
      {semester && (
        <StartForm
          semester={semester}
          onStarted={() => {
            setNow(Date.now());
            reload();
          }}
        />
      )}
      {cancelError && <p className="message error">{cancelError}</p>}
      {runs.data && clock && runs.data.runs.length === 0 && <p className="message">{t.empty}</p>}
      {runs.data && clock && runs.data.runs.length > 0 && (
        <table className="generation-runs">
          <thead>
            <tr>
              <th>{t.requested}</th>
              <th>{t.status}</th>
              <th>{t.time}</th>
              <th className="number">{t.seed}</th>
              <th>{t.base}</th>
              <th>{t.outcome}</th>
              <th />
            </tr>
          </thead>
          <tbody>
            {runs.data.runs.map((run) => (
              <tr key={run.id}>
                <td className="moment">{formatMoment(run.created_at)}</td>
                <td className={`run-status ${run.status}`}>{t.statuses[run.status]}</td>
                <td className="moment">{progressLabel(run, clock, Math.max(now, clock.receivedAt))}</td>
                <td className="number">{run.settings.seed}</td>
                <td>{baseLabel(run.settings) ?? s.none}</td>
                <td>
                  <Outcome run={run} />
                </td>
                <td>
                  {isActive(run) && (
                    <button type="button" onClick={() => cancel(run)}>
                      {t.cancel}
                    </button>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </>
  );
}
