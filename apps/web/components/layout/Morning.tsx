import { useState } from "react";
import { api } from "@/lib/api";
import { useApiData } from "@/lib/use-api-data";
import { useI18n } from "@/lib/i18n/context";
import { councilText } from "../robot/council-text";
import { localDate } from "../robot/brief";

async function briefing() {
  const [counts, laws] = await Promise.allSettled([
    api.briefTotals(),
    api.decisions({ important: true, status: "new" }),
  ]);
  return {
    counts: counts.status === "fulfilled" ? counts.value : null,
    laws: laws.status === "fulfilled" ? laws.value.items.filter((d) => d.source === "lexuz") : null,
  };
}

export function Morning({ id }: { id: string }) {
  const [day] = useState(() => {
    const now = new Date();
    const hour = Number(
      new Intl.DateTimeFormat("en-GB", { timeZone: "Asia/Tashkent", hour: "2-digit", hourCycle: "h23" }).format(now),
    );
    if (hour < 5 || hour >= 12) return "";
    try {
      if (localStorage.getItem("hamroh:brief:" + id) === localDate(now)) return "";
    } catch {}
    return localDate(now);
  });
  const [hidden, hide] = useState(false);
  if (!day || hidden) return null;
  return (
    <Report
      day={day}
      close={() => {
        hide(true);
        try {
          localStorage.setItem("hamroh:brief:" + id, day);
        } catch {}
      }}
    />
  );
}

function Report({ day, close }: { day: string; close: () => void }) {
  const { language } = useI18n();
  const t = councilText(language);
  const { data } = useApiData(briefing);
  if (!data || data.counts?.day !== day) return null;
  const counts = data.counts;
  const law = data.laws?.[0];
  return (
    <aside aria-label={t.brief.title} aria-live="polite" className="flex shrink-0 items-start gap-3 border-b border-line bg-panel px-4 py-3 text-sm">
      <div className="min-w-0 flex-1">
        <strong>
          {{ uz: "Assalomu alaykum", ru: "Доброе утро", en: "Good morning" }[language]} · {day}
        </strong>
        <p>
          {counts.agenda && t.brief.report.agenda(counts.agenda.length)}{" "}
          {t.brief.report.tasks(counts.overdue, counts.due)} {t.brief.report.appeals(counts.appeals)}{" "}
          {data.laws ? t.brief.report.laws(data.laws.length) : t.brief.partial}
        </p>
        {counts.agenda?.[0] && (
          <details>
            <summary className="cursor-pointer truncate">
              {counts.agenda[0].time} · {counts.agenda[0].title}
            </summary>
            <ol className="max-h-24 overflow-y-auto">
              {counts.agenda.map((event) => (
                <li key={event.id}>
                  {event.time || "—"} · {event.title} · {event.place}
                </li>
              ))}
            </ol>
          </details>
        )}
        {law && /^https:\/\/(www\.)?lex\.uz\//i.test(law.url) && (
          <a href={law.url} className="block truncate underline" target="_blank" rel="noopener noreferrer">
            Lex.uz · {law.title} ↗
          </a>
        )}
      </div>
      <button onClick={close} type="button" aria-label={t.stage.close} className="px-2 text-xl">
        ×
      </button>
    </aside>
  );
}
