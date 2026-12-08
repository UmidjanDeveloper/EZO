"use client";

import { Button, Card } from "@ezo/ui";
import { useEffect, useState } from "react";
import { apiUrl } from "@/lib/api";
import { useI18n } from "@/lib/i18n/context";

interface SearchStatus {
  general_web_configured: boolean;
  lexuz_enabled: boolean;
  chain: { name: string; cooling_down: boolean }[];
}

interface Probe {
  providers: { name: string; outcome: string; message: string }[];
}

const labels = {
  uz: ["Qidiruv holati", "Internet", "Sozlangan", "Sozlanmagan", "Yoqilgan", "O‘chiq",
    "Jonli qidiruvni sinash", "Sinov provayder kvotasidan foydalanadi", "Natijani olib bo‘lmadi", "Kutilmoqda"],
  en: ["Search status", "Web search", "Configured", "Unconfigured", "Enabled", "Disabled",
    "Test live search", "Uses provider quota", "Could not load the result", "Cooling down"],
  ru: ["Состояние поиска", "Веб-поиск", "Настроен", "Не настроен", "Включён", "Выключен",
    "Проверить поиск", "Расходует квоту провайдера", "Не удалось получить результат", "Ожидание"],
} as const;

export function SearchDiagnostics({ authHeaders }: { authHeaders: () => HeadersInit }) {
  const { language } = useI18n();
  const [title, web, configured, unconfigured, enabled, disabled, test, cost, failed, cooldown] = labels[language];
  const [status, setStatus] = useState<SearchStatus | null>(null);
  const [probe, setProbe] = useState<Probe | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(false);

  useEffect(() => {
    const controller = new AbortController();
    fetch(`${apiUrl()}/api/status/web-search`, { headers: authHeaders(), signal: controller.signal })
      .then(async response => {
        if (!response.ok) throw new Error("Search status unavailable");
        setStatus(await response.json());
      })
      .catch(() => { if (!controller.signal.aborted) setError(true); });
    return () => controller.abort();
  }, [authHeaders]);

  async function runProbe() {
    setBusy(true);
    setError(false);
    setProbe(null);
    try {
      const response = await fetch(`${apiUrl()}/api/status/web-search/test`, { headers: authHeaders(), method: "POST" });
      if (!response.ok) throw new Error("Search probe unavailable");
      setProbe(await response.json());
    } catch {
      setError(true);
    } finally {
      setBusy(false);
    }
  }

  return <Card className="flex flex-col gap-3 p-5">
    <h3 className="font-semibold">{title}</h3>
    {status && <div className="flex flex-wrap gap-4 text-sm">
      <span>{web} · {status.general_web_configured ? configured : unconfigured}</span>
      <span>Lex.uz · {status.lexuz_enabled ? enabled : disabled}</span>
    </div>}
    {status && status.chain.length > 0 && <>
      <p className="text-sm text-ink-muted">
        {status.chain.map(provider => provider.cooling_down ? `${provider.name} (${cooldown})` : provider.name).join(" → ")}
      </p>
      <div className="flex flex-wrap items-center gap-3">
        <Button variant="secondary" onClick={() => void runProbe()} disabled={busy} aria-busy={busy}>{test}</Button>
        <span className="text-xs text-ink-muted">{cost}</span>
      </div>
    </>}
    <div aria-live="polite" className="text-sm">
      {error && <p>{failed}</p>}
      {probe?.providers.map(row => <p key={row.name}>{row.name} · {row.outcome}{row.message ? ` · ${row.message}` : ""}</p>)}
    </div>
  </Card>;
}
