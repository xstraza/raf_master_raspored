/** Datumi su u obliku "2026-10-05", kako ih šalje server. */

/** "2026-10-05" → "5. 10. 2026." */
export function formatDate(date: string): string {
  const [year, month, day] = date.split("-").map(Number);
  return `${day}. ${month}. ${year}.`;
}
