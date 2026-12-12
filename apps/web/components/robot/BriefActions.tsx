import { useState } from "react";
import type { DistrictNotice } from "@ezo/shared";
import { api } from "@/lib/api";
import { NoticeCard } from "../district/NoticeCard";

export function Reminder({ id }: { id: string }) {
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
            !window.confirm(
              "Topshiriq matni va mas’ulni umumiy xabarnomalar bo‘limiga qoralama sifatida saqlaysizmi?",
            )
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
        Xabar qoralamasini yaratish
      </button>
      {error && (
        <small>Qoralama yaratilmadi. Vakolat, mas’ulning to‘liq ismi va topshiriq holatini tekshiring.</small>
      )}
    </div>
  );
}

export function Correction() {
  const [text, setText] = useState("");
  const [status, setStatus] = useState("");
  const [busy, setBusy] = useState(false);
  return (
    <details>
      <summary>Tuzatishni xotiraga yozish</summary>
      <label>
        Keyingi javoblarda hisobga olinadigan izoh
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
            setStatus("Profil xotirasiga saqlandi.");
          } catch {
            setStatus("Saqlanmadi. Izohni tekshiring.");
          } finally {
            setBusy(false);
          }
        }}
      >
        Profilga saqlash
      </button>
      <small role="status">{status}</small>
    </details>
  );
}
