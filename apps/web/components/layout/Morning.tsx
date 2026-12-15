import type { MorningBrief } from "@ezo/shared";
import { CalendarClock, ChevronRight, ClipboardList, ListTodo, TrendingDown, Volume2, VolumeX } from "lucide-react";
import Link from "next/link";
import { useCallback, useState } from "react";
import { api } from "@/lib/api";
import { useApiData } from "@/lib/use-api-data";
import { useI18n } from "@/lib/i18n/context";
import { speak, speechSynthesisSupported } from "@/lib/speech";
import { localDate } from "../robot/brief";
import { councilText } from "../robot/council-text";

const ICONS: Record<string, typeof ListTodo> = {
  meetings: CalendarClock,
  tasks_yesterday: ListTodo,
  tasks_overdue: ListTodo,
  tasks_today: ListTodo,
  appeals_overdue: ListTodo,
  employment: TrendingDown,
  decision: ClipboardList,
};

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
  const { data } = useApiData(useCallback(() => api.morningBrief(language), [language]));
  const [speaking, setSpeaking] = useState(false);
  if (!data || data.day !== day) return null;
  return <BriefCard brief={data} close={close} speaking={speaking} setSpeaking={setSpeaking} language={language} />;
}

/** Today's briefing from the database, readable at a glance and spoken on request. */
export function BriefCard({
  brief,
  close,
  speaking,
  setSpeaking,
  language,
}: {
  brief: MorningBrief;
  close: () => void;
  speaking: boolean;
  setSpeaking: (value: boolean) => void;
  language: "uz" | "ru" | "en";
}) {
  const t = councilText(language);
  const label = t.brief.title;
  const listen = { uz: "Eshitish", ru: "Прослушать", en: "Listen" }[language];
  const stop = { uz: "To‘xtatish", ru: "Стоп", en: "Stop" }[language];
  const show = { uz: "Ko‘rsat", ru: "Показать", en: "Show" }[language];
  const toggle = () => {
    if (speaking) {
      window.speechSynthesis.cancel();
      setSpeaking(false);
      return;
    }
    setSpeaking(true);
    void speak(brief.speech, language).finally(() => setSpeaking(false));
  };
  return (
    <aside aria-label={label} aria-live="polite" data-testid="morning-brief" className="flex shrink-0 items-start gap-3 border-b border-line bg-panel px-4 py-3 text-sm">
      <div className="min-w-0 flex-1">
        <div className="flex flex-wrap items-center gap-2">
          <strong>
            {brief.greeting} <span className="font-normal text-ink-muted">· {brief.day}</span>
          </strong>
          {speechSynthesisSupported() ? (
            <button type="button" onClick={toggle} className="inline-flex items-center gap-1 rounded-full border border-line px-2 py-0.5 text-xs text-ink-muted hover:text-ink" data-testid="morning-listen">
              {speaking ? <VolumeX size={13} /> : <Volume2 size={13} />} {speaking ? stop : listen}
            </button>
          ) : null}
        </div>
        {brief.items.length === 0 ? (
          <p className="text-ink-muted">{brief.speech.replace(brief.greeting, "").trim()}</p>
        ) : (
          <ul className="mt-1 flex flex-col gap-1">
            {brief.items.map((item) => {
              const Icon = ICONS[item.kind] ?? ListTodo;
              return (
                <li key={item.kind}>
                  <details>
                    <summary className="flex cursor-pointer items-start gap-1.5">
                      <Icon size={14} className="mt-0.5 shrink-0 text-accent" />
                      <span>{item.text}</span>
                    </summary>
                    {item.details.length ? (
                      <ol className="ml-5 mt-0.5 list-disc text-xs text-ink-muted">
                        {item.details.map((line) => (
                          <li key={line}>{line}</li>
                        ))}
                      </ol>
                    ) : null}
                    {item.link ? (
                      <Link href={item.link} className="ml-5 inline-flex items-center text-xs text-accent hover:underline">
                        {show} <ChevronRight size={12} />
                      </Link>
                    ) : null}
                  </details>
                </li>
              );
            })}
          </ul>
        )}
        {brief.offer ? (
          <Link href={brief.offer.link} className="mt-2 inline-flex items-center gap-1.5 rounded-lg border border-accent/40 bg-accent/10 px-2.5 py-1 text-xs font-medium text-accent hover:bg-accent/15" data-testid="morning-offer">
            <ClipboardList size={13} /> {brief.offer.question} — {show}
          </Link>
        ) : null}
      </div>
      <button onClick={close} type="button" aria-label={t.stage.close} className="px-2 text-xl">
        ×
      </button>
    </aside>
  );
}
