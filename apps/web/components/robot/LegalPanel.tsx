import type { LanguageCode } from "@ezo/shared";
import { api } from "@/lib/api";
import { useApiData } from "@/lib/use-api-data";
import { legalDocuments, type StageCitation } from "./articles";
import styles from "./council.module.css";

const copy = {
  uz: { sources: "Lex.uz hujjatlari", recent: "Kuzatuvdagi so‘nggi qarorlar", missing: "Javobga Lex.uz manbasi biriktirilmagan", error: "Qarorlar ro‘yxati yuklanmadi", empty: "Kuzatuvda sanasi ko‘rsatilgan qaror yo‘q" },
  ru: { sources: "Документы Lex.uz", recent: "Последние отслеживаемые решения", missing: "К ответу не приложен источник Lex.uz", error: "Не удалось загрузить решения", empty: "Нет отслеживаемых решений с датой" },
  en: { sources: "Lex.uz documents", recent: "Latest tracked decisions", missing: "No Lex.uz source attached to this answer", error: "Unable to load decisions", empty: "No dated decisions in the tracker" },
};

async function loadRecent() {
  const { items } = await api.decisions();
  return legalDocuments(items
    .filter(d => d.source === "lexuz" && d.adopted_on && d.status !== "dismissed")
    .sort((a,b) => b.adopted_on!.localeCompare(a.adopted_on!))
    .map(d => ({ url: d.url, title: [d.adopted_on, d.number, d.title].filter(Boolean).join(" · ") }))
  ).slice(0,5);
}

function Links({ items }: { items: ReturnType<typeof legalDocuments> }) {
  return <ul className={styles.legalLinks}>{items.map(({ href, title }) =>
    <li key={href}><a target="_blank" rel="noopener noreferrer" href={href}>{title} ↗</a></li>
  )}</ul>;
}

function Recent({ language }: { language: LanguageCode }) {
  const { data, error, loading } = useApiData(loadRecent);
  const t = copy[language];
  return <div aria-busy={loading}>
    <h3>{t.recent}</h3>
    {loading ? "…" : error ? t.error : data?.length ? <Links items={data} /> : t.empty}
  </div>;
}

export function LegalPanel({ language, reply, sources, recent }: {
  language: LanguageCode; reply: string; sources: StageCitation[]; recent: boolean;
}) {
  const items = legalDocuments(sources);
  const t = copy[language];
  return <article data-testid="legal-panel">
    <strong data-aim="">{items.length ? t.sources : t.missing}</strong>
    {items.length > 0 ? <Links items={items} /> : recent && <Recent language={language} />}
    <p>{reply}</p>
  </article>;
}
