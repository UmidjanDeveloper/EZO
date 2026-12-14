import { useState } from "react";
import type { DistrictNotice } from "@ezo/shared";
import { useApiData } from "@/lib/use-api-data";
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
          if (!window.confirm(t.actions.confirmDraft)) return;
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
      {error && <small>{t.actions.draftFailed}</small>}
    </div>
  );
}

export function Correction({ t }: { t: CouncilText }) {
  const [open, setOpen] = useState(false);
  return (
    <details onToggle={(e) => setOpen(e.currentTarget.open)}>
      <summary>{t.actions.correction}</summary>
      {open && <Corrections t={t} />}
    </details>
  );
}

async function corrections() {
  const records = await api.listMemories({ memoryType: "profile" });
  return records.filter((item) => item.category === "learning" && item.source === "user" && !item.sensitive);
}

function Corrections({ t }: { t: CouncilText }) {
  const { data, error, reload } = useApiData(corrections);
  const [text, setText] = useState("");
  const [selected, select] = useState("");
  const [busy, setBusy] = useState(false);
  const [status, setStatus] = useState("");
  const uz = t.locale === "uz-UZ",
    ru = t.locale === "ru-RU";
  const removeLabel = uz ? "Tuzatishni o‘chirish" : ru ? "Удалить исправление" : "Delete correction";
  const prior = data?.find((item) => item.id === selected);
  async function submit(remove: boolean) {
    const content = text.trim();
    if (busy || !data || (!remove && content.length < 3)) return;
    if (!remove && data.some((item) => item.id !== selected && item.content === content)) {
      setStatus(uz ? "Bu tuzatish avval saqlangan." : ru ? "Уже сохранено." : "Already saved.");
      return;
    }
    if (!window.confirm((remove ? removeLabel : t.actions.saveProfile) + "?\n" + (remove ? prior?.content : content)))
      return;
    setBusy(true);
    try {
      if (remove && prior) await api.deleteMemory(prior.id);
      else if (prior) await api.updateMemory(prior.id, { content });
      else if (!remove) await api.createMemory({ content, memory_type: "profile", category: "learning" });
      setText("");
      select("");
      reload();
      setStatus(remove ? (uz ? "O‘chirildi" : ru ? "Удалено" : "Deleted") : t.actions.saved);
    } catch {
      setStatus(t.actions.notSaved);
    } finally {
      setBusy(false);
    }
  }
  if (!data)
    return error ? (
      <button type="button" onClick={reload}>
        {t.brief.failed} ↻
      </button>
    ) : (
      <small>{t.brief.loading}</small>
    );
  return (
    <div className="grid gap-2">
      <select
        aria-label={t.actions.correction}
        value={selected}
        disabled={busy}
        onChange={(e) => {
          select(e.target.value);
          setText(data.find((item) => item.id === e.target.value)?.content ?? "");
          setStatus("");
        }}
      >
        <option value="">{uz ? "Yangi tuzatish" : ru ? "Новое исправление" : "New correction"}</option>
        {data.map((item) => (
          <option key={item.id} value={item.id}>
            {item.content.slice(0, 80)}
          </option>
        ))}
      </select>
      <label>
        {t.actions.correctionLabel}
        <textarea
          className="block w-full rounded-lg bg-slate-900 p-2"
          maxLength={1000}
          value={text}
          disabled={busy}
          onChange={(e) => {
            setText(e.target.value);
            setStatus("");
          }}
        />
      </label>
      <div className="flex flex-wrap gap-3">
        <button
          type="button"
          className="text-cyan-200"
          disabled={busy || text.trim().length < 3 || prior?.content === text.trim()}
          onClick={() => void submit(false)}
        >
          {t.actions.saveProfile}
        </button>
        {prior && (
          <button type="button" className="text-rose-200" disabled={busy} onClick={() => void submit(true)}>
            {removeLabel}
          </button>
        )}
      </div>
      <small role="status">{status}</small>
    </div>
  );
}
