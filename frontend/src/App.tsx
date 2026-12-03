import { useEffect, useState } from "react";

type Health = { status: string; database: string };

type State =
  | { kind: "loading" }
  | { kind: "loaded"; health: Health }
  | { kind: "unreachable" };

function describe(state: State): string {
  switch (state.kind) {
    case "loading":
      return "Provera u toku…";
    case "unreachable":
      return "Bekend nije dostupan.";
    case "loaded":
      return state.health.database === "ok"
        ? "Bekend radi i povezan je sa bazom."
        : "Bekend radi, ali baza nije dostupna.";
  }
}

export default function App() {
  const [state, setState] = useState<State>({ kind: "loading" });

  useEffect(() => {
    fetch("/api/health")
      .then((response) => response.json() as Promise<Health>)
      .then((health) => setState({ kind: "loaded", health }))
      .catch(() => setState({ kind: "unreachable" }));
  }, []);

  return (
    <main>
      <h1>Raspored nastave</h1>
      <p>{describe(state)}</p>
    </main>
  );
}
