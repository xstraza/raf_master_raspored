import { useCallback, useEffect, useState } from "react";

export type Loaded<T> = { data: T | null; loading: boolean; failed: boolean; reload: () => void };

/** Učitava podatke kad se promeni neka od zavisnosti ili se pozove `reload`. Zastareli odgovori se odbacuju. */
export function useLoad<T>(load: () => Promise<T>, dependencies: unknown[]): Loaded<T> {
  const [state, setState] = useState<Omit<Loaded<T>, "reload">>({ data: null, loading: true, failed: false });
  const [version, setVersion] = useState(0);
  const reload = useCallback(() => setVersion((previous) => previous + 1), []);

  useEffect(() => {
    let current = true;
    setState((previous) => ({ ...previous, loading: true, failed: false }));
    load()
      .then((data) => current && setState({ data, loading: false, failed: false }))
      .catch(() => current && setState({ data: null, loading: false, failed: true }));
    return () => {
      current = false;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [...dependencies, version]);

  return { ...state, reload };
}
