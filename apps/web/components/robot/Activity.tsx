import { useState } from "react";
import { api } from "@/lib/api";
import { useApiData } from "@/lib/use-api-data";
import type { CouncilText } from "./council-text";

export function Activity({ t }: { t: CouncilText }) {
  const [open, setOpen] = useState(false);
  return (
    <details onToggle={(e) => setOpen(e.currentTarget.open)}>
      <summary>
        {t.locale === "uz-UZ"
          ? "Hisob xavfsizligi va amallar tarixi"
          : t.locale === "ru-RU"
            ? "Защита и история действий"
            : "Security and activity"}
      </summary>
      {open && <Report t={t} />}
    </details>
  );
}
function Report({ t }: { t: CouncilText }) {
  const { data, error, reload } = useApiData(api.myActivity);
  const uz = t.locale === "uz-UZ",
    ru = t.locale === "ru-RU";
  if (!data)
    return error ? (
      <button type="button" onClick={reload}>
        {t.brief.failed} ↻
      </button>
    ) : (
      <small>{t.brief.loading}</small>
    );
  const rows: [string, boolean][] = [
    [uz ? "Kirishda 2FA" : ru ? "2FA при входе" : "Sign-in 2FA", data.managed_totp],
    [uz ? "Ovoz modeli" : ru ? "Модель голоса" : "Speaker model", data.speaker],
    [uz ? "Avtomatik xotira" : ru ? "Автозапоминание" : "Automatic memory", data.capture],
    [uz ? "Xotiradan foydalanish" : ru ? "Использование памяти" : "Memory recall", data.recall],
  ];
  return (
    <section>
      {rows.map(([name, on]) => (
        <div key={name} className="flex justify-between gap-3">
          <span>{name}</span>
          <span className={on ? "text-teal-300" : "text-amber-300"}>
            {on ? (uz ? "Faol" : ru ? "Вкл" : "On") : uz ? "O‘chiq" : ru ? "Выкл" : "Off"}
          </span>
        </div>
      ))}
      {!data.managed_totp && (
        <small>
          {uz
            ? "Ikki bosqichli kirishni sozlash uchun administratorga murojaat qiling."
            : ru
              ? "Обратитесь к администратору для включения 2FA."
              : "Ask the administrator to configure two-factor sign-in."}
        </small>
      )}
      <ol className="mt-3 max-h-44 overflow-y-auto border-t border-white/15">
        {data.events.map(({ action, at }, i) => (
          <li key={i} className="flex flex-wrap justify-between gap-1 py-1 text-xs">
            <span>{action}</span>
            <time dateTime={at}>{new Date(at).toLocaleString(t.locale, { timeZone: "Asia/Tashkent" })}</time>
          </li>
        ))}
      </ol>
    </section>
  );
}
