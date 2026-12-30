import type { Evaluation } from "../api";
import { ruleLabel } from "../generation";
import { s } from "../strings";

const t = s.schedule.score;

/** Ocena verzije rasporeda, sa razlaganjem po pravilu. Verzija bez prekršaja ima samo zbir. */
export function VersionScore({ evaluation }: { evaluation: Evaluation }) {
  const summary = t.summary(evaluation.score, evaluation.hard_violations);
  if (evaluation.rules.length === 0) return <p className="count">{summary}</p>;
  return (
    <details className="version-score">
      <summary className={evaluation.hard_violations > 0 ? "broken" : undefined}>{summary}</summary>
      <p className="hint">{t.hint}</p>
      <table>
        <thead>
          <tr>
            <th>{t.rule}</th>
            <th className="number">{t.violations}</th>
            <th className="number">{t.units}</th>
            <th className="number">{t.penalty}</th>
          </tr>
        </thead>
        <tbody>
          {evaluation.rules.map((rule) => (
            <tr key={`${rule.kind}:${rule.is_hard}`} className={rule.is_hard ? "hard" : undefined}>
              <td>{ruleLabel(rule.kind)}</td>
              <td className="number">{rule.violations}</td>
              <td className="number">{rule.units}</td>
              <td className="number">{rule.is_hard ? t.hard : rule.penalty}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </details>
  );
}
