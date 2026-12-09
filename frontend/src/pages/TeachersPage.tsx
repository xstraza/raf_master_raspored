import { useState } from "react";

import { api, type Teacher, type TeacherInput, type TeacherTitle } from "../api";
import { DeleteDialog, Field, FormDialog, LoadedList, PageHeading, RowActions } from "../components";
import { s } from "../strings";
import { useLoad } from "../useLoad";

function TeacherForm({
  teacher,
  onClose,
  onSaved,
}: {
  teacher: Teacher | null;
  onClose: () => void;
  onSaved: () => void;
}) {
  const [values, setValues] = useState<TeacherInput>({
    first_name: teacher?.first_name ?? "",
    last_name: teacher?.last_name ?? "",
    email: teacher?.email ?? "",
    title: teacher?.title ?? "teacher",
  });
  const set = (change: Partial<TeacherInput>) => setValues((previous) => ({ ...previous, ...change }));

  async function save() {
    if (teacher) await api.updateTeacher(teacher.id, values);
    else await api.createTeacher(values);
    onSaved();
  }

  return (
    <FormDialog title={teacher ? s.teachers.edit : s.teachers.add} onSave={save} onClose={onClose}>
      <Field label={s.teachers.firstName}>
        <input
          value={values.first_name}
          onChange={(event) => set({ first_name: event.target.value })}
          required
          maxLength={100}
          autoFocus
        />
      </Field>
      <Field label={s.teachers.lastName}>
        <input
          value={values.last_name}
          onChange={(event) => set({ last_name: event.target.value })}
          required
          maxLength={100}
        />
      </Field>
      <Field label={s.teachers.email}>
        <input
          type="email"
          value={values.email ?? ""}
          onChange={(event) => set({ email: event.target.value })}
          maxLength={255}
        />
      </Field>
      <Field label={s.teachers.titleColumn}>
        <select value={values.title} onChange={(event) => set({ title: event.target.value as TeacherTitle })}>
          <option value="teacher">{s.teachers.titles.teacher}</option>
          <option value="assistant">{s.teachers.titles.assistant}</option>
        </select>
      </Field>
    </FormDialog>
  );
}

export default function TeachersPage() {
  const [q, setQ] = useState("");
  const [title, setTitle] = useState<TeacherTitle | "">("");
  const teachers = useLoad(() => api.teachers({ q, title }), [q, title]);
  const [editing, setEditing] = useState<Teacher | "new" | null>(null);
  const [deleting, setDeleting] = useState<Teacher | null>(null);

  return (
    <>
      <PageHeading title={s.teachers.title} onAdd={() => setEditing("new")} />
      <div className="filters">
        <Field label={s.search}>
          <input
            type="search"
            value={q}
            placeholder={s.teachers.searchPlaceholder}
            onChange={(event) => setQ(event.target.value)}
          />
        </Field>
        <Field label={s.teachers.titleColumn}>
          <select value={title} onChange={(event) => setTitle(event.target.value as TeacherTitle | "")}>
            <option value="">{s.all}</option>
            <option value="teacher">{s.teachers.titles.teacher}</option>
            <option value="assistant">{s.teachers.titles.assistant}</option>
          </select>
        </Field>
      </div>
      <LoadedList state={teachers}>
        {(items) => (
          <>
            <p className="count">{s.shown(items.length)}</p>
            <table>
              <thead>
                <tr>
                  <th>{s.teachers.lastName}</th>
                  <th>{s.teachers.firstName}</th>
                  <th>{s.teachers.email}</th>
                  <th>{s.teachers.titleColumn}</th>
                  <th />
                </tr>
              </thead>
              <tbody>
                {items.map((teacher) => (
                  <tr key={teacher.id}>
                    <td>{teacher.last_name}</td>
                    <td>{teacher.first_name}</td>
                    <td>{teacher.email && <a href={`mailto:${teacher.email}`}>{teacher.email}</a>}</td>
                    <td>{s.teachers.titles[teacher.title]}</td>
                    <RowActions onEdit={() => setEditing(teacher)} onDelete={() => setDeleting(teacher)} />
                  </tr>
                ))}
              </tbody>
            </table>
          </>
        )}
      </LoadedList>
      {editing && (
        <TeacherForm
          teacher={editing === "new" ? null : editing}
          onClose={() => setEditing(null)}
          onSaved={() => {
            setEditing(null);
            teachers.reload();
          }}
        />
      )}
      {deleting && (
        <DeleteDialog
          question={s.teachers.confirmDelete(`${deleting.first_name} ${deleting.last_name}`)}
          onDelete={async () => {
            await api.deleteTeacher(deleting.id);
            setDeleting(null);
            teachers.reload();
          }}
          onClose={() => setDeleting(null)}
        />
      )}
    </>
  );
}
