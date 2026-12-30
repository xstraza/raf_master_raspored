import { describe, expect, test } from "vitest";

import {
  cellsOf,
  inputOf,
  invert,
  landing,
  marksOf,
  windowScore,
  paintDay,
  paintRect,
  paintSlot,
  stateOf,
  statusOf,
} from "./availability";

const grid = { days: [0, 1, 2, 3, 4], slots_per_day: 4 };
const empty = marksOf({ unavailable: [], avoid: [], prefer: [] });

describe("mreža dostupnosti", () => {
  test("ćelije iz odgovora servera dobijaju svoje stanje, a ostale su slobodne", () => {
    const marks = marksOf({ unavailable: [[0, 0]], avoid: [[1, 1]], prefer: [[2, 2]] });

    expect(stateOf(marks, 0, 0)).toBe("unavailable");
    expect(stateOf(marks, 1, 1)).toBe("avoid");
    expect(stateOf(marks, 2, 2)).toBe("prefer");
    expect(stateOf(marks, 3, 3)).toBe("free");
  });

  test("pravougaonik se boji između dve ćelije, u bilo kom smeru", () => {
    const expected = [
      [1, 1],
      [1, 2],
      [2, 1],
      [2, 2],
    ];

    expect(cellsOf(paintRect(empty, grid, [1, 1], [2, 2], "avoid"), "avoid")).toEqual(expected);
    expect(cellsOf(paintRect(empty, grid, [2, 2], [1, 1], "avoid"), "avoid")).toEqual(expected);
  });

  test("pravougaonik prati redosled dana u mreži kad dani nisu uzastopni", () => {
    const marks = paintRect(empty, { days: [0, 2, 4], slots_per_day: 4 }, [0, 0], [4, 0], "prefer");

    expect(cellsOf(marks, "prefer")).toEqual([
      [0, 0],
      [2, 0],
      [4, 0],
    ]);
  });

  test("novo stanje zamenjuje staro, a slobodno briše oznaku", () => {
    const marked = paintRect(empty, grid, [0, 0], [0, 3], "unavailable");
    const repainted = paintRect(marked, grid, [0, 1], [0, 2], "prefer");
    const cleared = paintRect(repainted, grid, [0, 0], [0, 1], "free");

    expect(cellsOf(repainted, "unavailable")).toEqual([
      [0, 0],
      [0, 3],
    ]);
    expect(cellsOf(cleared, "unavailable")).toEqual([[0, 3]]);
    expect(cellsOf(cleared, "prefer")).toEqual([[0, 2]]);
  });

  test("bojenje ne menja polaznu mrežu", () => {
    paintRect(empty, grid, [0, 0], [4, 3], "unavailable");

    expect(empty.size).toBe(0);
  });

  test("ceo dan i isti slot u svim danima", () => {
    expect(cellsOf(paintDay(empty, grid, 3, "unavailable"), "unavailable")).toEqual([
      [3, 0],
      [3, 1],
      [3, 2],
      [3, 3],
    ]);
    expect(cellsOf(paintSlot(empty, grid, 2, "avoid"), "avoid")).toEqual([
      [0, 2],
      [1, 2],
      [2, 2],
      [3, 2],
      [4, 2],
    ]);
  });

  test("obrtanje menja slobodno i „ne može”, a ostala stanja ostaju", () => {
    const free = paintRect(paintDay(empty, grid, 0, "unavailable"), grid, [1, 0], [1, 0], "prefer");

    const inverted = invert(free, grid);

    expect(cellsOf(inverted, "unavailable")).toHaveLength(15);
    expect(stateOf(inverted, 0, 0)).toBe("free");
    expect(stateOf(inverted, 1, 0)).toBe("prefer");
    expect(stateOf(inverted, 1, 1)).toBe("unavailable");
    expect(invert(inverted, grid)).toEqual(free);
  });

  test("stanje unosa", () => {
    const entry = { entered: true, no_restrictions: false, unconfirmed: false };

    expect(statusOf({ ...entry, entered: false })).toBe("none");
    expect(statusOf(entry)).toBe("entered");
    expect(statusOf({ ...entry, no_restrictions: true })).toBe("no_restrictions");
    // Preuzet unos čeka potvrdu, i kad je „bez ograničenja”.
    expect(statusOf({ ...entry, unconfirmed: true })).toBe("unconfirmed");
    expect(statusOf({ ...entry, no_restrictions: true, unconfirmed: true })).toBe("unconfirmed");
  });

  test("serveru idu ćelije po stanju, a „bez ograničenja” samo uz praznu mrežu", () => {
    const rest = { avoid_priority: 2, prefer_priority: 4, note: "posle 15h", no_restrictions: true };
    const marks = paintRect(empty, grid, [4, 1], [4, 0], "avoid");

    expect(inputOf(marks, rest)).toEqual({
      unavailable: [],
      avoid: [
        [4, 0],
        [4, 1],
      ],
      prefer: [],
      ...rest,
      no_restrictions: false,
    });
    expect(inputOf(empty, rest).no_restrictions).toBe(true);
  });
});

describe("čas u mreži nastavnika", () => {
  const marks = marksOf({ unavailable: [[0, 0]], avoid: [[0, 1]], prefer: [[2, 2]] });

  test("svaki slot se računa prema ćeliji u koju pada", () => {
    expect(landing(marks, 0, 0, 3)).toEqual({ unavailable: 1, avoid: 1, prefer: 1 });
  });

  test("čas u željenoj ćeliji ništa ne krši", () => {
    expect(landing(marks, 2, 2, 1)).toEqual({ unavailable: 0, avoid: 0, prefer: 0 });
  });

  test("slobodna ćelija se računa samo kad nastavnik ima željene ćelije", () => {
    const withoutWishes = marksOf({ unavailable: [[0, 0]], avoid: [], prefer: [] });

    expect(landing(withoutWishes, 1, 0, 2)).toEqual({ unavailable: 0, avoid: 0, prefer: 0 });
    expect(landing(marks, 1, 0, 2)).toEqual({ unavailable: 0, avoid: 0, prefer: 2 });
  });

  test("nastavnik bez unosa nema prekršaje", () => {
    expect(landing(undefined, 0, 0, 3)).toEqual({ unavailable: 0, avoid: 0, prefer: 0 });
  });
});

describe("windowScore", () => {
  const violation = (kind: string, teacher_id: number, is_hard: boolean, penalty: number) => ({
    constraint_id: is_hard && kind !== "unavailable" ? null : 1,
    placement_id: 1,
    class_session_id: 1,
    teacher_id,
    group_id: null,
    day: null,
    course_id: null,
    kind,
    reason: "",
    is_hard,
    priority: is_hard ? null : penalty,
    slots: 1,
    penalty,
  });
  const evaluation = {
    score: 5,
    hard_violations: 3,
    rules: [],
    violations: [
      violation("unavailable", 1, true, 0),
      violation("avoid", 1, false, 3),
      violation("prefer", 2, false, 2),
      violation("teacher_overlap", 1, true, 0),
      violation("room_type", 2, true, 0),
    ],
    teachers: [],
  };

  test("counts only time window violations, not the basic rules", () => {
    expect(windowScore(evaluation)).toEqual({ score: 5, hard_violations: 1 });
  });

  test("can be limited to one teacher", () => {
    expect(windowScore(evaluation, 1)).toEqual({ score: 3, hard_violations: 1 });
    expect(windowScore(evaluation, 2)).toEqual({ score: 2, hard_violations: 0 });
    expect(windowScore(evaluation, 3)).toEqual({ score: 0, hard_violations: 0 });
  });
});
