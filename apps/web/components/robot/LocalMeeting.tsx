import { useState } from "react";
import { api } from "@/lib/api";
import { saveBlob } from "@/lib/download";
import { parseTasks } from "./brief";

export function Downloads({ id }: { id: string }) {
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
      {error && <span role="alert">Yuklab bo‘lmadi</span>}
    </div>
  );
}

export function LocalMeeting({ close }: { close: () => void }) {
  const [notes, setNotes] = useState("");
  const [lines, setLines] = useState("");
  const [saved, setSaved] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(false);
  const tasks = parseTasks(lines);
  return (
    <section className="absolute inset-x-4 top-[12%] z-40 mx-auto max-h-[75dvh] max-w-lg overflow-auto rounded-2xl border border-sky-300/40 bg-slate-950 p-5 text-sm">
      <button type="button" disabled={busy} className="float-right" onClick={close}>
        Yopish
      </button>
      <h2 className="mb-3 text-lg">Yopiq yig‘ilish</h2>
      {saved ? (
        <>
          <p>Bayonnoma saqlandi. Telegramga yuborilmadi.</p>
          <Downloads id={saved} />
        </>
      ) : (
        <>
          <p>Qo‘lda kiritilgan matn Hamroh serverida saqlanadi. AI va ovoz xizmatlariga yuborilmaydi.</p>
          <label>
            Bayonnoma
            <textarea
              disabled={busy}
              maxLength={30000}
              value={notes}
              onChange={(e) => setNotes(e.target.value)}
              className="my-2 block h-[20dvh] w-full rounded-xl bg-slate-900 p-3"
            />
          </label>
          <label>
            Har qatorda bitta topshiriq · vazifa | mas’ul | YYYY-MM-DD
            <textarea
              disabled={busy}
              value={lines}
              onChange={(e) => setLines(e.target.value)}
              className="my-2 block w-full rounded-xl bg-slate-900 p-3"
              placeholder="Hisobot tayyorlash | Aliyev | 2027-01-15"
            />
          </label>
          {!tasks && <p>Qatorlar va sanalarni tekshiring. Ko‘pi bilan 30 ta topshiriq.</p>}
          {error && <p role="alert">Natija tasdiqlanmadi. Qayta urinishdan oldin brifingni tekshiring.</p>}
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
            Bayonnoma va {tasks?.length ?? 0} ta topshiriqni saqlash
          </button>
        </>
      )}
    </section>
  );
}
