/** Tekst iz baze prikazuje se kao tekst, nikad kao HTML (OWASP A05, rizik R11 iz docs/bezbednost.md). */
import { readdirSync, readFileSync } from "node:fs";
import { join } from "node:path";

import { renderToStaticMarkup } from "react-dom/server";
import { expect, test } from "vitest";

import { DeleteDialog, LoadedList } from "./components";
import { s } from "./strings";

const scripts = ["<script>alert(1)</script>", "<img src=x onerror=alert(1)>", '"><svg onload=alert(1)>'];

test.each(scripts)("ime nastavnika %s u tabeli ostaje tekst", (name) => {
  const teachers = [{ id: 1, first_name: name, last_name: name }];
  const html = renderToStaticMarkup(
    <LoadedList state={{ data: teachers, loading: false, failed: false, reload: () => {} }}>
      {(items) => (
        <table>
          <tbody>
            {items.map((teacher) => (
              <tr key={teacher.id}>
                <td title={teacher.last_name}>{teacher.last_name}</td>
                <td>{teacher.first_name}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </LoadedList>,
  );

  expect(html).not.toMatch(/<(script|img|svg)/);
  expect(html).toContain("&lt;");
});

test.each(scripts)("ime nastavnika %s u pitanju pred brisanje ostaje tekst", (name) => {
  const html = renderToStaticMarkup(
    <DeleteDialog question={s.teachers.confirmDelete(`${name} ${name}`)} onDelete={async () => {}} onClose={() => {}} />,
  );

  expect(html).not.toMatch(/<(script|img|svg)/);
  expect(html).toContain("&lt;");
});

test("nijedan fajl ne upisuje HTML mimo React-a", () => {
  const unsafe = /dangerouslySetInnerHTML|innerHTML|outerHTML|insertAdjacentHTML|document\.write|\beval\(|new Function\(/;
  const directory = import.meta.dirname;
  const files = (readdirSync(directory, { recursive: true }) as string[]).filter(
    (file) => /\.tsx?$/.test(file) && !file.endsWith(".test.ts") && !file.endsWith(".test.tsx"),
  );

  expect(files.length).toBeGreaterThan(20);
  expect(files.filter((file) => unsafe.test(readFileSync(join(directory, file), "utf8")))).toEqual([]);
});
