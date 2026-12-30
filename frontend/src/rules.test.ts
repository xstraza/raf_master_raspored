import { describe, expect, test } from "vitest";

import type { Rule } from "./api";
import { draftOf, isChanged, isValid } from "./rules";

const limit: Rule = {
  type: "daily_limit",
  label: "Dnevna granica",
  enabled: true,
  weight: 2,
  default_weight: 2,
  parameters: { group_limit: 8, teacher_limit: 6 },
};

describe("rule draft", () => {
  test("starts equal to the stored rule and does not share its parameters", () => {
    const draft = draftOf(limit);

    expect(draft).toEqual({ enabled: true, weight: 2, parameters: { group_limit: 8, teacher_limit: 6 } });
    expect(isChanged(limit, draft)).toBe(false);
    draft.parameters.group_limit = 7;
    expect(limit.parameters.group_limit).toBe(8);
  });

  test("is changed when the state, the weight or a parameter differs", () => {
    expect(isChanged(limit, { ...draftOf(limit), enabled: false })).toBe(true);
    expect(isChanged(limit, { ...draftOf(limit), weight: 3 })).toBe(true);
    expect(isChanged(limit, { ...draftOf(limit), parameters: { group_limit: 8, teacher_limit: 5 } })).toBe(true);
  });

  test("is valid only with whole numbers inside the allowed range", () => {
    expect(isValid(draftOf(limit))).toBe(true);
    expect(isValid({ ...draftOf(limit), weight: 0 })).toBe(true);
    expect(isValid({ ...draftOf(limit), weight: -1 })).toBe(false);
    expect(isValid({ ...draftOf(limit), parameters: { early_until: 0, late_from: 9 } })).toBe(true);
    expect(isValid({ ...draftOf(limit), parameters: { early_until: -1, late_from: 9 } })).toBe(false);
    expect(isValid({ ...draftOf(limit), weight: 101 })).toBe(false);
    expect(isValid({ ...draftOf(limit), weight: 2.5 })).toBe(false);
    expect(isValid({ ...draftOf(limit), weight: Number.NaN })).toBe(false);
    expect(isValid({ ...draftOf(limit), parameters: { group_limit: 0, teacher_limit: 6 } })).toBe(false);
    expect(isValid({ ...draftOf(limit), parameters: { group_limit: 8, teacher_limit: 25 } })).toBe(false);
  });
});
