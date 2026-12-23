/** Pravljenje časova i grupa za testove. */
import type { Placement, PlacementGroup } from "./api";

let nextId = 1;

export function group(name: string, program: string | null, year: number | null): PlacementGroup {
  return {
    id: nextId++,
    name,
    study_program: program === null ? null : { id: nextId++, code: program, name: null },
    study_year: year,
  };
}

type Options = {
  coursePrograms?: string[];
  studySemester?: number;
  day?: number;
  start?: number;
  duration?: number;
  roomId?: number;
};

export function placement(groups: PlacementGroup[], options: Options = {}): Placement {
  const { coursePrograms = ["RN"], studySemester = 1, day = 0, start = 0, duration = 2, roomId = 1 } = options;
  return {
    id: nextId++,
    day,
    start_slot: start,
    duration_slots: duration,
    date: null,
    class_type: "lecture",
    course: {
      id: 1,
      name: "Predmet",
      study_semester: studySemester,
      study_programs: coursePrograms.map((code) => ({ id: nextId++, code, name: null })),
    },
    teacher: { id: 1, first_name: "Ime", last_name: "Prezime" },
    room: { id: roomId, name: `Raf ${roomId}` },
    student_groups: groups,
  };
}
