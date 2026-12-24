import { useEffect, useId, useRef, useState, type FormEvent, type KeyboardEvent, type ReactNode } from "react";

import { ApiError } from "./api";
import { searchOptions } from "./search";
import { s } from "./strings";
import type { Loaded } from "./useLoad";

/** Prikazuje stanje učitavanja, grešku, prazan rezultat ili sadržaj. */
export function LoadedList<T>({
  state,
  empty = s.noResults,
  children,
}: {
  state: Loaded<T[]>;
  empty?: string;
  children: (items: T[]) => ReactNode;
}) {
  if (state.failed) return <p className="message error">{s.loadError}</p>;
  if (state.data === null) return <p className="message">{s.loading}</p>;
  if (state.data.length === 0) return <p className="message">{empty}</p>;
  return <div className={state.loading ? "stale" : undefined}>{children(state.data)}</div>;
}

export function Field({ label, children }: { label: string; children: ReactNode }) {
  return (
    <label className="field">
      <span>{label}</span>
      {children}
    </label>
  );
}

/**
 * Izbor jedne stavke kucanjem: polje prikazuje izabranu stavku, a kad dobije
 * fokus prazni se i nudi listu koja se sužava dok se kuca. Strelice biraju,
 * Enter potvrđuje, Escape ili izlazak iz polja vraća prethodni izbor.
 */
export function Combobox({
  label,
  options,
  value,
  onChange,
}: {
  label: string;
  options: { id: number; label: string }[];
  value: number;
  onChange: (id: number) => void;
}) {
  const id = useId();
  const input = useRef<HTMLInputElement>(null);
  const activeItem = useRef<HTMLLIElement>(null);
  // null znači da je lista zatvorena.
  const [query, setQuery] = useState<string | null>(null);
  const [active, setActive] = useState(0);

  const selected = options.find((option) => option.id === value);
  const found = query === null ? [] : searchOptions(options, query);
  const activeIndex = Math.min(active, found.length - 1);

  useEffect(() => {
    activeItem.current?.scrollIntoView({ block: "nearest" });
  }, [activeIndex, query]);

  function openList() {
    setQuery("");
    setActive(Math.max(0, options.findIndex((option) => option.id === value)));
  }

  function choose(chosen: number) {
    setQuery(null);
    input.current?.blur();
    if (chosen !== value) onChange(chosen);
  }

  function onKeyDown(event: KeyboardEvent) {
    if (query === null) {
      if (event.key === "ArrowDown" || event.key === "ArrowUp") {
        event.preventDefault();
        openList();
      }
      return;
    }
    if (event.key === "ArrowDown" || event.key === "ArrowUp") {
      event.preventDefault();
      if (found.length === 0) return;
      const step = event.key === "ArrowDown" ? 1 : -1;
      setActive((activeIndex + step + found.length) % found.length);
    } else if (event.key === "Enter") {
      event.preventDefault();
      if (found[activeIndex]) choose(found[activeIndex].id);
    } else if (event.key === "Escape") {
      event.preventDefault();
      setQuery(null);
      input.current?.blur();
    }
  }

  return (
    <div className="field combobox">
      <label htmlFor={id}>{label}</label>
      <div className="combobox-box">
        <input
          ref={input}
          id={id}
          type="text"
          role="combobox"
          autoComplete="off"
          spellCheck={false}
          aria-expanded={query !== null}
          aria-controls={`${id}-list`}
          aria-autocomplete="list"
          aria-activedescendant={found[activeIndex] ? `${id}-${found[activeIndex].id}` : undefined}
          value={query ?? selected?.label ?? ""}
          placeholder={selected?.label ?? s.search}
          onFocus={openList}
          onClick={() => query === null && openList()}
          onBlur={() => setQuery(null)}
          onChange={(event) => {
            setQuery(event.target.value);
            setActive(0);
          }}
          onKeyDown={onKeyDown}
        />
        {query !== null && (
          // Pritisak na listu ne sme da oduzme fokus polju pre nego što se stavka izabere.
          <ul id={`${id}-list`} role="listbox" aria-label={label} onMouseDown={(event) => event.preventDefault()}>
            {found.map((option, index) => (
              <li
                key={option.id}
                id={`${id}-${option.id}`}
                ref={index === activeIndex ? activeItem : undefined}
                role="option"
                aria-selected={option.id === value}
                className={index === activeIndex ? "active" : undefined}
                onMouseMove={() => setActive(index)}
                onClick={() => choose(option.id)}
              >
                {option.label}
              </li>
            ))}
            {found.length === 0 && <li className="empty">{s.noMatches}</li>}
          </ul>
        )}
      </div>
    </div>
  );
}

export function Checkbox({
  label,
  checked,
  onChange,
}: {
  label: string;
  checked: boolean;
  onChange: (checked: boolean) => void;
}) {
  return (
    <label className="check">
      <input type="checkbox" checked={checked} onChange={(event) => onChange(event.target.checked)} />
      {label}
    </label>
  );
}

export function numberOrNull(value: string): number | null {
  return value === "" ? null : Number(value);
}

/** Naslov stranice sa dugmetom za dodavanje. */
export function PageHeading({ title, onAdd, disabled }: { title: string; onAdd: () => void; disabled?: boolean }) {
  return (
    <div className="heading">
      <h1>{title}</h1>
      <button type="button" className="primary" onClick={onAdd} disabled={disabled}>
        {s.add}
      </button>
    </div>
  );
}

/** Dugmad za izmenu i brisanje u redu tabele. */
export function RowActions({ onEdit, onDelete }: { onEdit: () => void; onDelete: () => void }) {
  return (
    <td className="row-actions">
      <button type="button" onClick={onEdit}>
        {s.edit}
      </button>
      <button type="button" onClick={onDelete}>
        {s.delete}
      </button>
    </td>
  );
}

function errorMessage(error: unknown, fallback: string): string {
  if (error instanceof ApiError && error.message) return error.message;
  if (error instanceof ApiError && error.status === 422) return s.invalidInput;
  return fallback;
}

/** Dijalog iznad stranice. Otvoren je dok je prikazan, a zatvara ga roditelj. */
export function Dialog({ title, onClose, children }: { title: string; onClose: () => void; children: ReactNode }) {
  const ref = useRef<HTMLDialogElement>(null);

  useEffect(() => {
    const dialog = ref.current!;
    dialog.showModal();
    return () => dialog.close();
  }, []);

  return (
    <dialog
      ref={ref}
      onCancel={(event) => {
        event.preventDefault();
        onClose();
      }}
    >
      <h2>{title}</h2>
      {children}
    </dialog>
  );
}

/**
 * Forma za unos i izmenu. `onSave` šalje podatke i zatvara dijalog. Ako server
 * odbije unos, dijalog ostaje otvoren sa unetim vrednostima i porukom.
 */
export function FormDialog({
  title,
  onSave,
  onClose,
  children,
}: {
  title: string;
  onSave: () => Promise<void>;
  onClose: () => void;
  children: ReactNode;
}) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function submit(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await onSave();
    } catch (caught) {
      setError(errorMessage(caught, s.saveError));
      setBusy(false);
    }
  }

  return (
    <Dialog title={title} onClose={onClose}>
      <form onSubmit={submit}>
        <div className="form-fields">{children}</div>
        {error && <p className="message error">{error}</p>}
        <div className="dialog-actions">
          <button type="button" onClick={onClose}>
            {s.cancel}
          </button>
          <button type="submit" className="primary" disabled={busy}>
            {s.save}
          </button>
        </div>
      </form>
    </Dialog>
  );
}

/**
 * Potvrda brisanja. Kad server odbije brisanje, prikazuje njegovo objašnjenje.
 * Ako server kaže da brisanje može da se potvrdi, nudi ponovni pokušaj sa potvrdom.
 */
export function DeleteDialog({
  question,
  onDelete,
  onClose,
}: {
  question: string;
  onDelete: (confirm: boolean) => Promise<void>;
  onClose: () => void;
}) {
  const [busy, setBusy] = useState(false);
  const [refusal, setRefusal] = useState<{ message: string; canConfirm: boolean } | null>(null);

  async function run() {
    setBusy(true);
    try {
      await onDelete(refusal?.canConfirm ?? false);
    } catch (caught) {
      setRefusal({
        message: errorMessage(caught, s.deleteError),
        canConfirm: caught instanceof ApiError && caught.canConfirm,
      });
      setBusy(false);
    }
  }

  return (
    <Dialog title={s.deleteTitle} onClose={onClose}>
      <p>{question}</p>
      {refusal && <p className="message error">{refusal.message}</p>}
      <div className="dialog-actions">
        <button type="button" onClick={onClose}>
          {refusal && !refusal.canConfirm ? s.close : s.cancel}
        </button>
        {(!refusal || refusal.canConfirm) && (
          <button type="button" className="danger" onClick={run} disabled={busy}>
            {refusal ? s.deleteAnyway : s.delete}
          </button>
        )}
      </div>
    </Dialog>
  );
}
