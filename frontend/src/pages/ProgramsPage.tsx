import { useState } from "react";

import { api, type StudyProgram, type StudyProgramInput } from "../api";
import { DeleteDialog, Field, FormDialog, LoadedList, PageHeading, RowActions } from "../components";
import { s } from "../strings";
import { useLoad } from "../useLoad";

function ProgramForm({
  program,
  onClose,
  onSaved,
}: {
  program: StudyProgram | null;
  onClose: () => void;
  onSaved: () => void;
}) {
  const [values, setValues] = useState<StudyProgramInput>({ code: program?.code ?? "", name: program?.name ?? "" });

  async function save() {
    if (program) await api.updateStudyProgram(program.id, values);
    else await api.createStudyProgram(values);
    onSaved();
  }

  return (
    <FormDialog title={program ? s.programs.edit : s.programs.add} onSave={save} onClose={onClose}>
      <Field label={s.programs.code}>
        <input
          value={values.code}
          onChange={(event) => setValues({ ...values, code: event.target.value })}
          required
          maxLength={20}
          autoFocus
        />
      </Field>
      <Field label={s.programs.name}>
        <input
          value={values.name ?? ""}
          onChange={(event) => setValues({ ...values, name: event.target.value })}
          maxLength={255}
        />
      </Field>
    </FormDialog>
  );
}

export default function ProgramsPage() {
  const programs = useLoad(api.studyPrograms, []);
  const [editing, setEditing] = useState<StudyProgram | "new" | null>(null);
  const [deleting, setDeleting] = useState<StudyProgram | null>(null);

  return (
    <>
      <PageHeading title={s.programs.title} onAdd={() => setEditing("new")} />
      <LoadedList state={programs} empty={s.noData}>
        {(items) => (
          <table>
            <thead>
              <tr>
                <th>{s.programs.code}</th>
                <th>{s.programs.name}</th>
                <th />
              </tr>
            </thead>
            <tbody>
              {items.map((program) => (
                <tr key={program.id}>
                  <td>{program.code}</td>
                  <td>{program.name}</td>
                  <RowActions onEdit={() => setEditing(program)} onDelete={() => setDeleting(program)} />
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </LoadedList>
      {editing && (
        <ProgramForm
          program={editing === "new" ? null : editing}
          onClose={() => setEditing(null)}
          onSaved={() => {
            setEditing(null);
            programs.reload();
          }}
        />
      )}
      {deleting && (
        <DeleteDialog
          question={s.programs.confirmDelete(deleting.code)}
          onDelete={async (confirm) => {
            await api.deleteStudyProgram(deleting.id, confirm);
            setDeleting(null);
            programs.reload();
          }}
          onClose={() => setDeleting(null)}
        />
      )}
    </>
  );
}
