/** Spisak izmena termina na stranici „Otkazani i nadoknađeni časovi”: filteri i veze ka rasporedu. */
import type { ChangeStatus, OccurrenceChange } from "./api";
import { mondayOf } from "./dates";

/** Izabrani filteri. Prazno znači bez tog filtera. */
export type ChangeFilter = {
  teacherId: number | null;
  courseId: number | null;
  groupId: number | null;
  status: ChangeStatus | null;
};

export const NO_FILTER: ChangeFilter = { teacherId: null, courseId: null, groupId: null, status: null };

export function filterChanges(changes: OccurrenceChange[], filter: ChangeFilter): OccurrenceChange[] {
  return changes.filter(
    ({ original, status }) =>
      (filter.teacherId === null || original.teacher.id === filter.teacherId) &&
      (filter.courseId === null || original.course.id === filter.courseId) &&
      (filter.groupId === null || original.student_groups.some((group) => group.id === filter.groupId)) &&
      (filter.status === null || status === filter.status),
  );
}

export type Option = { id: number; label: string };

function distinct(options: Option[]): Option[] {
  const byId = new Map(options.map((option) => [option.id, option]));
  return [...byId.values()].sort((a, b) => a.label.localeCompare(b.label, "sr-Latn", { numeric: true }));
}

/** Nastavnici, predmeti i grupe koji se javljaju u izmenama termina, za izbor u filterima. */
export function filterOptions(changes: OccurrenceChange[]): { teachers: Option[]; courses: Option[]; groups: Option[] } {
  const originals = changes.map((change) => change.original);
  return {
    teachers: distinct(
      originals.map(({ teacher }) => ({ id: teacher.id, label: `${teacher.last_name} ${teacher.first_name}` })),
    ),
    courses: distinct(originals.map(({ course }) => ({ id: course.id, label: course.name }))),
    groups: distinct(
      originals.flatMap((original) => original.student_groups.map((group) => ({ id: group.id, label: group.name }))),
    ),
  };
}

/** Adresa rasporeda nastavnika u nedelji datog datuma. */
export function weekLink(teacherId: number, date: string): string {
  return `/raspored?po=nastavnik&id=${teacherId}&nedelja=${mondayOf(date)}`;
}
