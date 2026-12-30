import type { ScheduleVersion } from "./api";
import { s } from "./strings";

/** Parametar adrese u kom je izabrana verzija rasporeda. */
export const VERSION_PARAM = "verzija";

/**
 * Verzija koju treba prikazati. Ništa znači konačnu, koju server bira sam. Izbor iz adrese važi
 * samo ako je to verzija ovog semestra. Kad konačne nema, prikazuje se prva u spisku, a to je najnovija.
 */
export function selectedVersion(versions: ScheduleVersion[], requested: string | null): number | null {
  const chosen = versions.find((version) => String(version.id) === requested);
  if (chosen) return chosen.id;
  if (versions.length === 0 || versions[0].status === "final") return null;
  return versions[0].id;
}

/** Naziv verzije sa stanjem, na primer „Generisana 30.12. (nacrt)”. */
export function versionLabel(version: Pick<ScheduleVersion, "name" | "status">): string {
  return `${version.name} (${s.schedule.versions[version.status]})`;
}
