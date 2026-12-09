import { useState } from "react";

import { api, type Course, type StudyProgram } from "../api";
import {
  Checkbox,
  DeleteDialog,
  Field,
  FormDialog,
  LoadedList,
  PageHeading,
  RowActions,
  numberOrNull,
} from "../components";
import { s } from "../strings";
import { useLoad } from "../useLoad";

const STUDY_SEMESTERS = [1, 2, 3, 4, 5, 6, 7, 8];

export function programCodes(course: Pick<Course, "study_programs">): string {
  return course.study_programs.length > 0
    ? course.study_programs.map((program) => program.code).join(", ")
    : s.courses.repeaters;
}

function NumberField({
  label,
  value,
  onChange,
  required = true,
}: {
  label: string;
  value: number | null;
  onChange: (value: number | null) => void;
  required?: boolean;
}) {
  return (
    <Field label={label}>
      <input
        type="number"
        min={0}
        value={value ?? ""}
        onChange={(event) => onChange(numberOrNull(event.target.value))}
        required={required}
      />
    </Field>
  );
}

function CourseForm({
  course,
  programs,
  onClose,
  onSaved,
}: {
  course: Course | null;
  programs: StudyProgram[];
  onClose: () => void;
  onSaved: () => void;
}) {
  const [name, setName] = useState(course?.name ?? "");
  const [studySemester, setStudySemester] = useState(course?.study_semester ?? 1);
  const [mandatory, setMandatory] = useState(course?.mandatory ?? true);
  const [programIds, setProgramIds] = useState(course?.study_programs.map((program) => program.id) ?? []);
  // Brojevi mogu biti prazni dok se kucaju. Obavezna polja forma ne šalje prazna.
  const [numbers, setNumbers] = useState<Record<string, number | null>>({
    lecture_hours: course?.lecture_hours ?? 0,
    exercise_hours: course?.exercise_hours ?? 0,
    practicum_hours: course?.practicum_hours ?? null,
    lecture_sessions: course?.lecture_sessions ?? 0,
    exercise_sessions: course?.exercise_sessions ?? 0,
  });
  const number = (field: string, label: string, required = true) => (
    <NumberField
      label={label}
      value={numbers[field]}
      onChange={(value) => setNumbers({ ...numbers, [field]: value })}
      required={required}
    />
  );

  async function save() {
    const input = {
      name,
      study_semester: studySemester,
      mandatory,
      lecture_hours: numbers.lecture_hours ?? 0,
      exercise_hours: numbers.exercise_hours ?? 0,
      practicum_hours: numbers.practicum_hours,
      lecture_sessions: numbers.lecture_sessions ?? 0,
      exercise_sessions: numbers.exercise_sessions ?? 0,
      study_program_ids: programIds,
    };
    if (course) await api.updateCourse(course.id, input);
    else await api.createCourse(input);
    onSaved();
  }

  return (
    <FormDialog title={course ? s.courses.edit : s.courses.add} onSave={save} onClose={onClose}>
      <div className="wide">
        <Field label={s.courses.name}>
          <input value={name} onChange={(event) => setName(event.target.value)} required maxLength={255} autoFocus />
        </Field>
      </div>
      <Field label={s.courses.studySemester}>
        <select value={studySemester} onChange={(event) => setStudySemester(Number(event.target.value))}>
          {STUDY_SEMESTERS.map((semester) => (
            <option key={semester} value={semester}>
              {semester}
            </option>
          ))}
        </select>
      </Field>
      <Checkbox label={s.courses.mandatory} checked={mandatory} onChange={setMandatory} />
      {number("lecture_hours", s.courses.lectureHours)}
      {number("lecture_sessions", s.courses.lectureSessions)}
      {number("exercise_hours", s.courses.exerciseHours)}
      {number("exercise_sessions", s.courses.exerciseSessions)}
      {number("practicum_hours", s.courses.practicumHours, false)}
      <fieldset className="wide">
        <legend>{s.courses.programs}</legend>
        {programs.map((program) => (
          <Checkbox
            key={program.id}
            label={program.code}
            checked={programIds.includes(program.id)}
            onChange={(checked) =>
              setProgramIds(checked ? [...programIds, program.id] : programIds.filter((id) => id !== program.id))
            }
          />
        ))}
      </fieldset>
      {course && <p className="message wide">{s.courses.editHint}</p>}
    </FormDialog>
  );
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
  const [editing, setEditing] = useState<Course | "new" | null>(null);
  const [deleting, setDeleting] = useState<Course | null>(null);

  return (
    <>
      <PageHeading title={s.courses.title} onAdd={() => setEditing("new")} />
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
                  <th />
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
                    <td>{course.mandatory === null ? s.none : course.mandatory ? s.courses.mandatory : s.courses.elective}</td>
                    <RowActions onEdit={() => setEditing(course)} onDelete={() => setDeleting(course)} />
                  </tr>
                ))}
              </tbody>
            </table>
          </>
        )}
      </LoadedList>
      {editing && (
        <CourseForm
          course={editing === "new" ? null : editing}
          programs={programs.data ?? []}
          onClose={() => setEditing(null)}
          onSaved={() => {
            setEditing(null);
            courses.reload();
          }}
        />
      )}
      {deleting && (
        <DeleteDialog
          question={s.courses.confirmDelete(`${deleting.name} (${programCodes(deleting)})`)}
          onDelete={async () => {
            await api.deleteCourse(deleting.id);
            setDeleting(null);
            courses.reload();
          }}
          onClose={() => setDeleting(null)}
        />
      )}
    </>
  );
}
