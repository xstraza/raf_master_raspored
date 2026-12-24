/**
 * Tekst bez dijakritika i velikih slova, da "cetkovic" nađe "Ćetković".
 * Slovo đ se kuca i kao "dj" i kao "d", pa se bira zamena.
 */
export function fold(text: string, dj = "dj"): string {
  return text
    .toLowerCase()
    .replace(/đ/g, dj)
    .normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "");
}

/**
 * Stavke čiji naziv sadrži svaku reč upita, bez obzira na redosled reči.
 * Prvo idu nazivi koji počinju upitom, zatim oni u kojima upit počinje neku reč,
 * pa ostali. Unutar iste grupe ostaje zatečeni redosled.
 */
export function searchOptions<T extends { label: string }>(options: T[], query: string): T[] {
  const words = fold(query).split(/\s+/).filter(Boolean);
  if (words.length === 0) return options;
  const whole = words.join(" ");

  const ranked: { option: T; rank: number }[] = [];
  for (const option of options) {
    const label = [fold(option.label), fold(option.label, "d")].find((folded) =>
      words.every((word) => folded.includes(word)),
    );
    if (label === undefined) continue;
    const labelWords = label.split(/[^\p{L}\p{N}]+/u);
    const rank = label.startsWith(whole) ? 0 : words.every((word) => labelWords.some((own) => own.startsWith(word))) ? 1 : 2;
    ranked.push({ option, rank });
  }
  return ranked.sort((a, b) => a.rank - b.rank).map((entry) => entry.option);
}
