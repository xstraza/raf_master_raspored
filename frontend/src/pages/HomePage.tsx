import { api } from "../api";
import { s } from "../strings";
import { useLoad } from "../useLoad";

export default function HomePage() {
  const health = useLoad(api.health, []);

  let status = s.health.checking;
  if (health.failed) status = s.health.unreachable;
  else if (health.data) status = health.data.database === "ok" ? s.health.ok : s.health.noDatabase;

  return (
    <>
      <h1>{s.appTitle}</h1>
      <p>{s.home.intro}</p>
      <p className="message">{status}</p>
    </>
  );
}
