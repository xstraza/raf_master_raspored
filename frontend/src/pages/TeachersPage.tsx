import { useState } from "react";

import { api, type TeacherTitle } from "../api";
import { Field, LoadedList } from "../components";
import { s } from "../strings";
import { useLoad } from "../useLoad";

export default function TeachersPage() {
  const [q, setQ] = useState("");
  const [title, setTitle] = useState<TeacherTitle | "">("");
  const teachers = useLoad(() => api.teachers({ q, title }), [q, title]);

  return (
    <>
      <h1>{s.teachers.title}</h1>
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
                </tr>
              </thead>
              <tbody>
                {items.map((teacher) => (
                  <tr key={teacher.id}>
                    <td>{teacher.last_name}</td>
                    <td>{teacher.first_name}</td>
                    <td>{teacher.email && <a href={`mailto:${teacher.email}`}>{teacher.email}</a>}</td>
                    <td>{s.teachers.titles[teacher.title]}</td>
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
