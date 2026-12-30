import { useState } from "react";
import { Link } from "react-router";

import { api, type ScheduleVersion } from "../api";
import { DeleteDialog, Field, FormDialog } from "../components";
import { s } from "../strings";
import { VERSION_PARAM } from "../versions";

const t = s.schedule.versions;
const NAME_LENGTH = 255;

type Action = "rename" | "copy" | "final" | "draft" | "delete";

/**
 * Radnje nad izabranom verzijom: preimenovanje, kopiranje, označavanje konačne i brisanje.
 * `onChanged` dobija verziju koju posle radnje treba prikazati, ili ništa kad izbor treba prepustiti stranici.
 */
export function VersionActions({
  version,
  finalVersion,
  started,
  onChanged,
}: {
  version: ScheduleVersion;
  /** Trenutna konačna verzija semestra, ako postoji. */
  finalVersion: ScheduleVersion | null;
  /** Semestar je pokrenut, pa se konačna verzija ne menja. */
  started: boolean;
  onChanged: (show: number | null) => void;
}) {
  const [action, setAction] = useState<Action | null>(null);
  const [name, setName] = useState("");
  const isFinal = version.status === "final";

  const open = (next: Action) => {
    setName(next === "copy" ? t.copyName(version.name).slice(0, NAME_LENGTH) : version.name);
    setAction(next);
  };
  const close = () => setAction(null);
  const done = (show: number | null) => {
    setAction(null);
    onChanged(show);
  };

  return (
    <div className="version-actions">
      <button type="button" onClick={() => open("rename")}>
        {t.rename}
      </button>
      <button type="button" onClick={() => open("copy")}>
        {t.copy}
      </button>
      {!started && (
        <button type="button" onClick={() => open(isFinal ? "draft" : "final")}>
          {isFinal ? t.makeDraft : t.makeFinal}
        </button>
      )}
      {!isFinal && (
        <button type="button" className="danger" onClick={() => open("delete")}>
          {s.delete}
        </button>
      )}
      {!started && <Link to={`/generisanje?${VERSION_PARAM}=${version.id}`}>{t.generate}</Link>}

      {action === "rename" && (
        <FormDialog
          title={t.renameTitle}
          onClose={close}
          onSave={async () => {
            await api.updateScheduleVersion(version.id, { name });
            done(version.id);
          }}
        >
          <Field label={t.name}>
            <input value={name} maxLength={NAME_LENGTH} required autoFocus onChange={(event) => setName(event.target.value)} />
          </Field>
        </FormDialog>
      )}
      {action === "copy" && (
        <FormDialog
          title={t.copyTitle}
          onClose={close}
          onSave={async () => {
            const copy = await api.copyScheduleVersion(version.id, name);
            done(copy.id);
          }}
        >
          <p className="message wide">{t.copyHint}</p>
          <Field label={t.name}>
            <input value={name} maxLength={NAME_LENGTH} required autoFocus onChange={(event) => setName(event.target.value)} />
          </Field>
        </FormDialog>
      )}
      {(action === "final" || action === "draft") && (
        <FormDialog
          title={action === "final" ? t.makeFinal : t.makeDraft}
          onClose={close}
          onSave={async () => {
            await api.updateScheduleVersion(version.id, { status: action });
            done(version.id);
          }}
        >
          <p className="wide">
            {action === "draft"
              ? t.confirmDraft(version.name)
              : finalVersion
                ? t.confirmReplace(version.name, finalVersion.name)
                : t.confirmFinal(version.name)}
          </p>
        </FormDialog>
      )}
      {action === "delete" && (
        <DeleteDialog
          question={t.confirmDelete(version.name)}
          onClose={close}
          onDelete={async () => {
            await api.deleteScheduleVersion(version.id);
            done(null);
          }}
        />
      )}
    </div>
  );
}
