import { expect, test } from "vitest";

import { fold, searchOptions } from "./search";

const options = ["Ana Đorđević", "Petar Ćetković", "Marko Petrović", "RAF 3 (učionica)", "Stepetar"].map((label, id) => ({
  id,
  label,
}));
const labels = (query: string) => searchOptions(options, query).map((option) => option.label);

test("prazan upit vraća sve stavke", () => {
  expect(searchOptions(options, "  ")).toBe(options);
});

test("ne razlikuje dijakritike ni velika slova", () => {
  expect(fold("Đorđević Čaša")).toBe("djordjevic casa");
  expect(labels("cetkovic")).toEqual(["Petar Ćetković"]);
  expect(labels("ĐORĐ")).toEqual(["Ana Đorđević"]);
  expect(labels("djordj")).toEqual(["Ana Đorđević"]);
  expect(labels("dordevic")).toEqual(["Ana Đorđević"]);
});

test("početak naziva ide pre početka reči, a on pre sredine reči", () => {
  expect(labels("pet")).toEqual(["Petar Ćetković", "Marko Petrović", "Stepetar"]);
});

test("reči upita mogu biti u bilo kom redosledu", () => {
  expect(labels("petro mar")).toEqual(["Marko Petrović"]);
});

test("bez poklapanja nema stavki", () => {
  expect(labels("xyz")).toEqual([]);
});
