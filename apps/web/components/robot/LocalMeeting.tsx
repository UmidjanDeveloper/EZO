import { useState } from "react";
import { api } from "@/lib/api";
import { saveBlob } from "@/lib/download";
import { parseTasks } from "./brief";
import type { CouncilText } from "./council-text";

export function Downloads({ id, t }: { id: string; t: CouncilText }) {
  const [error, setError] = useState(false);
  const download = async (pdf: boolean) => {
    setError(false);
    try {
      const { blob, filename } = await (pdf ? api.downloadExport(id, 1, "pdf") : api.downloadArtifact(id, 1));
      saveBlob(blob, filename);
    } catch {
      setError(true);
    }
  };
  return (
    <div className="flex gap-3 text-sky-200">
      <button type="button" onClick={() => void download(false)}>
        ↓ Word
      </button>
      <button type="button" onClick={() => void download(true)}>
        ↓ PDF
      </button>
      {error && <span role="alert">{t.meeting.downloadFailed}</span>}
    </div>
  );
}

export function LocalMeeting({ close, t }: { close: () => void; t: CouncilText }) {
  const [notes, setNotes] = useState("");
  const [lines, setLines] = useState("");
  const [saved, setSaved] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(false);
  const tasks = parseTasks(lines);
  return (
    <section className="absolute inset-x-4 top-[12%] z-40 mx-auto max-h-[75dvh] max-w-lg overflow-auto rounded-2xl border border-sky-300/40 bg-slate-950 p-5 text-sm">
      <button type="button" disabled={busy} className="float-right" onClick={close}>
        {t.meeting.close}
      </button>
      <h2 className="mb-3 text-lg">{t.meeting.title}</h2>
      {saved ? (
        <>
          <p>{t.meeting.saved}</p>
          <Downloads id={saved} t={t} />
        </>
      ) : (
        <>
          <p>{t.meeting.privacy}</p>
          <label>
            {t.meeting.minutes}
            <textarea
              disabled={busy}
              maxLength={30000}
              value={notes}
              onChange={(e) => setNotes(e.target.value)}
              className="my-2 block h-[20dvh] w-full rounded-xl bg-slate-900 p-3"
            />
          </label>
          <label>
            {t.meeting.tasks}
            <textarea
              disabled={busy}
              value={lines}
              onChange={(e) => setLines(e.target.value)}
              className="my-2 block w-full rounded-xl bg-slate-900 p-3"
              placeholder={t.meeting.example}
            />
          </label>
          {!tasks && <p>{t.meeting.checkLines}</p>}
          {error && <p role="alert">{t.meeting.notConfirmed}</p>}
          <button
            type="button"
            disabled={busy || !notes.trim() || !tasks}
            className="rounded-xl bg-sky-200 p-3 text-slate-950 disabled:opacity-40"
            onClick={async () => {
              if (!tasks || busy) return;
              setBusy(true);
              try {
                setSaved((await api.localMinutes(notes, tasks)).minutes_artifact_id);
              } catch {
                setError(true);
              } finally {
                setBusy(false);
              }
            }}
          >
            {t.meeting.save(tasks?.length ?? 0)}
          </button>
        </>
      )}
    </section>
  );
}
