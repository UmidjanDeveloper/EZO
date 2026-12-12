import { useState } from "react";
import type { DistrictNotice } from "@ezo/shared";
import { api } from "@/lib/api";
import { NoticeCard } from "../district/NoticeCard";
import type { CouncilText } from "./council-text";

export function Reminder({ id, t }: { id: string; t: CouncilText }) {
  const [draft, setDraft] = useState<DistrictNotice | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(false);
  if (draft) return <NoticeCard notice={draft} />;
  return (
    <div>
      <button
        type="button"
        className="text-xs text-cyan-200 underline"
        disabled={busy}
        onClick={async () => {
          if (
            !window.confirm(t.actions.confirmDraft)
          )
            return;
          setBusy(true);
          try {
            setDraft(await api.draftTaskNotice(id));
          } catch {
            setError(true);
          } finally {
            setBusy(false);
          }
        }}
      >
        {t.actions.createDraft}
      </button>
      {error && (
        <small>{t.actions.draftFailed}</small>
      )}
    </div>
  );
}

export function Correction({ t }: { t: CouncilText }) {
  const [text, setText] = useState("");
  const [status, setStatus] = useState("");
  const [busy, setBusy] = useState(false);
  return (
    <details>
      <summary>{t.actions.correction}</summary>
      <label>
        {t.actions.correctionLabel}
        <textarea
          className="block w-full rounded-lg bg-slate-900 p-2"
          value={text}
          maxLength={500}
          disabled={busy}
          onChange={(event) => {
            setText(event.target.value);
            setStatus("");
          }}
        />
      </label>
      <button
        type="button"
        className="text-cyan-200"
        disabled={busy || text.trim().length < 3}
        onClick={async () => {
          setBusy(true);
          try {
            await api.createMemory({ content: text.trim(), memory_type: "profile", category: "learning" });
            setText("");
            setStatus(t.actions.saved);
          } catch {
            setStatus(t.actions.notSaved);
          } finally {
            setBusy(false);
          }
        }}
      >
        {t.actions.saveProfile}
      </button>
      <small role="status">{status}</small>
    </details>
  );
}
