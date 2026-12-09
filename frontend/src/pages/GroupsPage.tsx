import { useEffect, useState } from "react";

import { api, type StudentGroup, type StudentGroupInput, type StudyProgram } from "../api";
import { DeleteDialog, Field, FormDialog, LoadedList, PageHeading, RowActions, numberOrNull } from "../components";
import { s } from "../strings";
import { useLoad } from "../useLoad";
import { semesterLabel } from "./AllocationsPage";

const STUDY_YEARS = [1, 2, 3, 4];

/** Nova grupa nastaje u izabranom semestru. Semestar postojeće grupe se ne menja. */
function GroupForm({
  group,
  semesterId,
  programs,
  onClose,
  onSaved,
}: {
  group: StudentGroup | null;
  semesterId: number;
  programs: StudyProgram[];
  onClose: () => void;
  onSaved: () => void;
}) {
  const [values, setValues] = useState<StudentGroupInput>({
    name: group?.name ?? "",
    study_program_id: group?.study_program?.id ?? null,
    study_year: group?.study_year ?? null,
    size: group?.size ?? null,
  });
  const set = (change: Partial<StudentGroupInput>) => setValues((previous) => ({ ...previous, ...change }));

  async function save() {
    if (group) await api.updateStudentGroup(group.id, values);
    else await api.createStudentGroup(semesterId, values);
    onSaved();
  }

  return (
    <FormDialog title={group ? s.groups.edit : s.groups.add} onSave={save} onClose={onClose}>
      <div className="wide">
        <Field label={s.groups.name}>
          <input
            value={values.name}
            onChange={(event) => set({ name: event.target.value })}
            required
            maxLength={300}
            autoFocus
          />
        </Field>
      </div>
      <div className="wide">
        <Field label={s.groups.program}>
          <select
            value={values.study_program_id ?? ""}
            onChange={(event) => set({ study_program_id: numberOrNull(event.target.value) })}
          >
            <option value="">{s.groups.repeaters}</option>
            {programs.map((program) => (
              <option key={program.id} value={program.id}>
                {program.name ? `${program.code} · ${program.name}` : program.code}
              </option>
            ))}
          </select>
        </Field>
      </div>
      <Field label={s.groups.studyYear}>
        <select
          value={values.study_year ?? ""}
          onChange={(event) => set({ study_year: numberOrNull(event.target.value) })}
        >
          <option value="">{s.none}</option>
          {STUDY_YEARS.map((year) => (
            <option key={year} value={year}>
              {year}
            </option>
          ))}
        </select>
      </Field>
      <Field label={s.groups.size}>
        <input
          type="number"
          min={1}
          value={values.size ?? ""}
          onChange={(event) => set({ size: numberOrNull(event.target.value) })}
        />
      </Field>
    </FormDialog>
  );
}

export default function GroupsPage() {
  const semesters = useLoad(api.semesters, []);
  const programs = useLoad(api.studyPrograms, []);
  const [semesterId, setSemesterId] = useState<number | null>(null);
  const [editing, setEditing] = useState<StudentGroup | "new" | null>(null);
  const [deleting, setDeleting] = useState<StudentGroup | null>(null);

  useEffect(() => {
    if (semesterId === null && semesters.data && semesters.data.length > 0) {
      setSemesterId(semesters.data[0].id);
    }
  }, [semesters.data, semesterId]);

  const groups = useLoad(
    () => (semesterId === null ? Promise.resolve([]) : api.studentGroups(semesterId)),
    [semesterId],
  );

  if (semesters.data && semesters.data.length === 0) {
    return (
      <>
        <h1>{s.groups.title}</h1>
        <p className="message">{s.allocations.noSemesters}</p>
      </>
    );
  }

  return (
    <>
      <PageHeading title={s.groups.title} onAdd={() => setEditing("new")} disabled={semesterId === null} />
      <div className="filters">
        <Field label={s.allocations.semester}>
          <select value={semesterId ?? ""} onChange={(event) => setSemesterId(numberOrNull(event.target.value))}>
            {(semesters.data ?? []).map((semester) => (
              <option key={semester.id} value={semester.id}>
                {semesterLabel(semester)}
              </option>
            ))}
          </select>
        </Field>
      </div>
      <LoadedList state={groups} empty={s.noData}>
        {(items) => (
          <>
            <p className="count">{s.shown(items.length)}</p>
            <table>
              <thead>
                <tr>
                  <th>{s.groups.name}</th>
                  <th>{s.groups.program}</th>
                  <th className="number">{s.groups.studyYear}</th>
                  <th className="number">{s.groups.size}</th>
                  <th />
                </tr>
              </thead>
              <tbody>
                {items.map((group) => (
                  <tr key={group.id}>
                    <td>{group.name}</td>
                    <td>{group.study_program?.code ?? s.groups.repeaters}</td>
                    <td className="number">{group.study_year}</td>
                    <td className="number">{group.size}</td>
                    <RowActions onEdit={() => setEditing(group)} onDelete={() => setDeleting(group)} />
                  </tr>
                ))}
              </tbody>
            </table>
          </>
        )}
      </LoadedList>
      {editing && semesterId !== null && (
        <GroupForm
          group={editing === "new" ? null : editing}
          semesterId={semesterId}
          programs={programs.data ?? []}
          onClose={() => setEditing(null)}
          onSaved={() => {
            setEditing(null);
            groups.reload();
          }}
        />
      )}
      {deleting && (
        <DeleteDialog
          question={s.groups.confirmDelete(deleting.name)}
          onDelete={async (confirm) => {
            await api.deleteStudentGroup(deleting.id, confirm);
            setDeleting(null);
            groups.reload();
          }}
          onClose={() => setDeleting(null)}
        />
      )}
    </>
  );
}
