import { useState } from "react";

import { api, ApiError, type Rule, type RuleInput, type Semester } from "../api";
import { draftOf, isChanged, isValid, limitOf, WEIGHT } from "../rules";
import { s } from "../strings";
import { useLoad } from "../useLoad";

function RuleRow({ semester, rule, onSaved }: { semester: Semester; rule: Rule; onSaved: () => void }) {
  const [draft, setDraft] = useState<RuleInput>(draftOf(rule));
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const changed = isChanged(rule, draft);
  const limits = s.rules.limits as Record<string, string>;

  async function save() {
    setSaving(true);
    setError(null);
    try {
      await api.setRule(semester.id, rule.type, draft);
      onSaved();
    } catch (caught) {
      setError(caught instanceof ApiError && caught.message ? caught.message : s.saveError);
    } finally {
      setSaving(false);
    }
  }

  return (
    <tr className={draft.enabled ? undefined : "muted"}>
      <td>
        <label>
          <input
            type="checkbox"
            checked={draft.enabled}
            onChange={(event) => setDraft({ ...draft, enabled: event.target.checked })}
          />{" "}
          {rule.label}
        </label>
        <div className="hint">{(s.rules.descriptions as Record<string, string>)[rule.type]}</div>
      </td>
      <td className="number">
        <input
          type="number"
          aria-label={s.rules.weight}
          min={WEIGHT.min}
          max={WEIGHT.max}
          value={Number.isNaN(draft.weight) ? "" : draft.weight}
          onChange={(event) => setDraft({ ...draft, weight: event.target.valueAsNumber })}
        />
        <div className="hint">{s.rules.defaultWeight(rule.default_weight)}</div>
      </td>
      <td>
        {Object.keys(rule.parameters).map((key) => (
          <label key={key} className="rule-limit">
            {limits[key] ?? key}{" "}
            <input
              type="number"
              min={limitOf(key).min}
              max={limitOf(key).max}
              value={Number.isNaN(draft.parameters[key]) ? "" : draft.parameters[key]}
              onChange={(event) =>
                setDraft({ ...draft, parameters: { ...draft.parameters, [key]: event.target.valueAsNumber } })
              }
            />
          </label>
        ))}
      </td>
      <td>
        <button type="button" onClick={save} disabled={!changed || !isValid(draft) || saving}>
          {s.save}
        </button>
        {changed && (
          <button type="button" className="link" onClick={() => setDraft(draftOf(rule))}>
            {s.cancel}
          </button>
        )}
        {error && <div className="message error">{error}</div>}
      </td>
    </tr>
  );
}

/** Pravila za ceo raspored u semestru: koja važe i koliko koja teži u oceni. */
export default function RulesPage() {
  const semesters = useLoad(api.semesters, []);
  const semester = semesters.data?.[0] ?? null;
  const rules = useLoad(
    () => (semester === null ? Promise.resolve(null) : api.rules(semester.id)),
    [semester?.id],
  );

  return (
    <>
      <h1>{s.rules.title}</h1>
      <p className="message">{s.rules.hint}</p>
      {(semesters.failed || rules.failed) && <p className="message error">{s.loadError}</p>}
      {semester && rules.data && (
        <table className="rules">
          <thead>
            <tr>
              <th>{s.rules.rule}</th>
              <th className="number">{s.rules.weight}</th>
              <th>{s.rules.parameters}</th>
              <th />
            </tr>
          </thead>
          <tbody>
            {rules.data.map((rule) => (
              // Ključ nosi sačuvano stanje, pa se red posle čuvanja vraća na njega.
              <RuleRow key={`${rule.type}:${JSON.stringify(rule)}`} semester={semester} rule={rule} onSaved={rules.reload} />
            ))}
          </tbody>
        </table>
      )}
    </>
  );
}
