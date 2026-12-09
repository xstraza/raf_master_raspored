import { useEffect, useState } from "react";

import { api, type Allocation, type Semester, type TeacherRef } from "../api";
import { Field, LoadedList, numberOrNull } from "../components";
import { s } from "../strings";
import { useLoad } from "../useLoad";
import { programCodes } from "./CoursesPage";

export function semesterLabel(semester: Semester): string {
  return `${semester.academic_year} ${s.allocations.terms[semester.term]}`;
}

function fullName(teacher: TeacherRef): string {
  return `${teacher.last_name} ${teacher.first_name}`;
}

/** Nastavnici i predmeti koji se javljaju u raspodeli semestra, za padajuće liste. */
function filterOptions(allocations: Allocation[]) {
  const teachers = new Map<number, string>();
  const courses = new Map<number, string>();
  for (const allocation of allocations) {
    teachers.set(allocation.teacher.id, fullName(allocation.teacher));
    courses.set(allocation.course.id, `${allocation.course.name} (${programCodes(allocation.course)})`);
  }
  const sorted = (options: Map<number, string>) =>
    [...options].sort((a, b) => a[1].localeCompare(b[1], "sr-Latn"));
  return { teachers: sorted(teachers), courses: sorted(courses) };
}

export default function AllocationsPage() {
  const semesters = useLoad(api.semesters, []);
  const [semesterId, setSemesterId] = useState<number | null>(null);
  const [teacherId, setTeacherId] = useState<number | null>(null);
  const [courseId, setCourseId] = useState<number | null>(null);

  useEffect(() => {
    if (semesterId === null && semesters.data && semesters.data.length > 0) {
      setSemesterId(semesters.data[0].id);
    }
  }, [semesters.data, semesterId]);

  // Cela raspodela semestra puni padajuće liste, a filtrirana se prikazuje.
  const everything = useLoad(
    () => (semesterId === null ? Promise.resolve([]) : api.allocations(semesterId)),
    [semesterId],
  );
  const shown = useLoad(
    () =>
      semesterId === null
        ? Promise.resolve([])
        : api.allocations(semesterId, { teacher_id: teacherId, course_id: courseId }),
    [semesterId, teacherId, courseId],
  );
  const options = filterOptions(everything.data ?? []);

  function chooseSemester(id: number | null) {
    setSemesterId(id);
    setTeacherId(null);
    setCourseId(null);
  }

  if (semesters.data && semesters.data.length === 0) {
    return (
      <>
        <h1>{s.allocations.title}</h1>
        <p className="message">{s.allocations.noSemesters}</p>
      </>
    );
  }

  return (
    <>
      <h1>{s.allocations.title}</h1>
      <div className="filters">
        <Field label={s.allocations.semester}>
          <select value={semesterId ?? ""} onChange={(event) => chooseSemester(numberOrNull(event.target.value))}>
            {(semesters.data ?? []).map((semester) => (
              <option key={semester.id} value={semester.id}>
                {semesterLabel(semester)}
              </option>
            ))}
          </select>
        </Field>
        <Field label={s.allocations.teacher}>
          <select value={teacherId ?? ""} onChange={(event) => setTeacherId(numberOrNull(event.target.value))}>
            <option value="">{s.all}</option>
            {options.teachers.map(([id, label]) => (
              <option key={id} value={id}>
                {label}
              </option>
            ))}
          </select>
        </Field>
        <Field label={s.allocations.course}>
          <select value={courseId ?? ""} onChange={(event) => setCourseId(numberOrNull(event.target.value))}>
            <option value="">{s.all}</option>
            {options.courses.map(([id, label]) => (
              <option key={id} value={id}>
                {label}
              </option>
            ))}
          </select>
        </Field>
      </div>
      <LoadedList state={shown}>
        {(items) => (
          <>
            <p className="count">
              {s.allocations.summary(
                items.length,
                items.reduce((total, allocation) => total + allocation.class_sessions.length, 0),
              )}
            </p>
            <table>
              <thead>
                <tr>
                  <th>{s.allocations.course}</th>
                  <th>{s.courses.programs}</th>
                  <th>{s.allocations.classType}</th>
                  <th>{s.allocations.teacher}</th>
                  <th className="number">{s.allocations.sessionCount}</th>
                  <th>{s.allocations.classSessions}</th>
                </tr>
              </thead>
              <tbody>
                {items.map((allocation) => (
                  <tr key={allocation.id}>
                    <td>{allocation.course.name}</td>
                    <td>{programCodes(allocation.course)}</td>
                    <td>{s.allocations.classTypes[allocation.class_type]}</td>
                    <td>{fullName(allocation.teacher)}</td>
                    <td className="number">{allocation.session_count}</td>
                    <td>
                      <ul className="chips">
                        {allocation.class_sessions.map((classSession) => (
                          <li key={classSession.id}>
                            {s.allocations.classSession(classSession.ordinal, classSession.duration_slots)}
                            {classSession.student_groups.length > 0 &&
                              ` · ${classSession.student_groups.map((group) => group.name).join(", ")}`}
                          </li>
                        ))}
                      </ul>
                    </td>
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
