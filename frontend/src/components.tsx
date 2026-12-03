import type { ReactNode } from "react";

import { s } from "./strings";
import type { Loaded } from "./useLoad";

/** Prikazuje stanje učitavanja, grešku, prazan rezultat ili sadržaj. */
export function LoadedList<T>({
  state,
  children,
}: {
  state: Loaded<T[]>;
  children: (items: T[]) => ReactNode;
}) {
  if (state.failed) return <p className="message error">{s.loadError}</p>;
  if (state.data === null) return <p className="message">{s.loading}</p>;
  if (state.data.length === 0) return <p className="message">{s.noResults}</p>;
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

export function numberOrNull(value: string): number | null {
  return value === "" ? null : Number(value);
}
