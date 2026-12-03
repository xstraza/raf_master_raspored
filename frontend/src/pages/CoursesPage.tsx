import { useState } from "react";

import { api, type Course } from "../api";
import { Field, LoadedList, numberOrNull } from "../components";
import { s } from "../strings";
import { useLoad } from "../useLoad";

const STUDY_SEMESTERS = [1, 2, 3, 4, 5, 6, 7, 8];

export function programCodes(course: Pick<Course, "study_programs">): string {
  return course.study_programs.length > 0
    ? course.study_programs.map((program) => program.code).join(", ")
    : s.courses.repeaters;
}

export default function CoursesPage() {
  const [q, setQ] = useState("");
  const [programId, setProgramId] = useState<number | null>(null);
  const [studySemester, setStudySemester] = useState<number | null>(null);
  const programs = useLoad(api.studyPrograms, []);
  const courses = useLoad(
    () => api.courses({ q, study_program_id: programId, study_semester: studySemester }),
    [q, programId, studySemester],
  );

  return (
    <>
      <h1>{s.courses.title}</h1>
      <div className="filters">
        <Field label={s.search}>
          <input
            type="search"
            value={q}
            placeholder={s.courses.searchPlaceholder}
            onChange={(event) => setQ(event.target.value)}
          />
        </Field>
        <Field label={s.courses.program}>
          <select value={programId ?? ""} onChange={(event) => setProgramId(numberOrNull(event.target.value))}>
            <option value="">{s.all}</option>
            {(programs.data ?? []).map((program) => (
              <option key={program.id} value={program.id}>
                {program.code}
              </option>
            ))}
          </select>
        </Field>
        <Field label={s.courses.semester}>
          <select
            value={studySemester ?? ""}
            onChange={(event) => setStudySemester(numberOrNull(event.target.value))}
          >
            <option value="">{s.all}</option>
            {STUDY_SEMESTERS.map((semester) => (
              <option key={semester} value={semester}>
                {semester}
              </option>
            ))}
          </select>
        </Field>
      </div>
      <LoadedList state={courses}>
        {(items) => (
          <>
            <p className="count">
              {s.shown(items.length)}. {s.courses.hint}
            </p>
            <table>
              <thead>
                <tr>
                  <th>{s.courses.name}</th>
                  <th>{s.courses.programs}</th>
                  <th className="number">{s.courses.semester}</th>
                  <th>{s.courses.lectures}</th>
                  <th>{s.courses.exercises}</th>
                  <th>{s.courses.kind}</th>
                </tr>
              </thead>
              <tbody>
                {items.map((course) => (
                  <tr key={course.id}>
                    <td>{course.name}</td>
                    <td>{programCodes(course)}</td>
                    <td className="number">{course.study_semester}</td>
                    <td>{s.courses.hoursAndSessions(course.lecture_hours, course.lecture_sessions)}</td>
                    <td>{s.courses.hoursAndSessions(course.exercise_hours, course.exercise_sessions)}</td>
                    <td>{course.mandatory ? s.courses.mandatory : s.courses.elective}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </>
        )}
      </LoadedList>
    </>
  );
}
