/** Pravila za ceo raspored: nacrt reda dok ga korisnik menja. */
import type { Rule, RuleInput } from "./api";

export const WEIGHT = { min: 1, max: 100 };
export const LIMIT = { min: 1, max: 24 };

export function draftOf(rule: Rule): RuleInput {
  return { enabled: rule.enabled, weight: rule.weight, parameters: { ...rule.parameters } };
}

/** Da li se nacrt razlikuje od sačuvanog pravila. */
export function isChanged(rule: Rule, draft: RuleInput): boolean {
  return (
    rule.enabled !== draft.enabled ||
    rule.weight !== draft.weight ||
    Object.keys(rule.parameters).some((key) => rule.parameters[key] !== draft.parameters[key])
  );
}

/** Da li nacrt sme da se sačuva: težina i granice su celi brojevi u dozvoljenom opsegu. */
export function isValid(draft: RuleInput): boolean {
  const within = (value: number, range: { min: number; max: number }) =>
    Number.isInteger(value) && value >= range.min && value <= range.max;
  return within(draft.weight, WEIGHT) && Object.values(draft.parameters).every((value) => within(value, LIMIT));
}
