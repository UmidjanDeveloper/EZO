import { useState, useEffect, useRef, useMemo } from "react";
import type { LanguageCode } from "@ezo/shared";
import villages from "../../lib/geo/xatirchi-villages.json";
import { STAGE_AGENTS } from "./NeuralAgents";
import { articlesFor, clauseNumbers, articleNumbers, type Article, type StageCitation } from "./articles";
import { LegalPanel } from "./LegalPanel";
import { Briefing } from "./Briefing";
import { councilText } from "./council-text";
import {important} from "./atlas-model";
import styles from "./council.module.css";

function normalize(text: string) {
  return text.toLowerCase().replace(/[‘’ʻʼ`]/g, "'");
}

type Measurement = { name: string; percent: number };
export function MapModel({
  focus,
  choose,
  values,
}: {
  focus: string;
  choose: (name: string) => void;
  values: Measurement[];
}) {
  const canvas = useRef<HTMLCanvasElement>(null);
  const model = useRef<ReturnType<typeof import("./district-mesh").mountDistrict> | null>(null);
  const current = useRef({ focus, values });
  const [fallback, setFallback] = useState(false);
  useEffect(() => {
    current.current = { focus, values };
    model.current?.focus(focus, values);
  }, [focus, values]);
  useEffect(() => {
    let cancelled = false;
    void import("./district-mesh")
      .then(({ mountDistrict }) => {
        if (cancelled || !canvas.current) return;
        model.current = mountDistrict(canvas.current, choose);
        model.current.focus(current.current.focus, current.current.values);
      })
      .catch(() => {
        if (!cancelled) setFallback(true);
      });
    return () => {
      cancelled = true;
      model.current?.dispose();
      model.current = null;
    };
  }, [choose]);
  return fallback ? (
    <svg viewBox="278 -12 1085 780">
      {villages.map((v) => (
        <path
          key={v.id}
          d={v.d}
          fill={focus === v.name ? "#ffcf79" : "#145e76"}
          stroke="#86eeff"
          strokeWidth="3"
          onClick={() => choose(v.name)}
        />
      ))}
    </svg>
  ) : (
    <canvas data-aim="" aria-label="Xatirchi 3D" ref={canvas} onPointerMove={(e) => e.stopPropagation()} />
  );
}

function ArticleDeck({ items, spoken }: { items: Article[]; spoken: string }) {
  const [manual, setManual] = useState<number | null>(null);
  const number = articleNumbers(spoken).at(-1);
  const clause=clauseNumbers(spoken).at(-1);
  const automatic = items.findIndex((a) => a.heading === number + "-modda" || a.heading === clause + "-band");
  const index = Math.min(items.length - 1, manual ?? Math.max(0, automatic));
  const item = items[index];
  const highlight=important(item.text);
  const start=highlight?item.text.indexOf(highlight):-1;
  return (
    <div className={styles.deck} onPointerMove={(e) => e.stopPropagation()}>
      <nav>
        {items.map((article, i) => (
          <button
            type="button"
            data-aim={index === i ? "" : undefined}
            data-aim-x="0.05"
            key={i}
            aria-pressed={index === i}
            onClick={() => setManual(i)}
          >
            {article.heading}
          </button>
        ))}
        {manual !== null && (
          <button type="button" onClick={() => setManual(null)}>
            Auto
          </button>
        )}
      </nav>
      <article
        key={index}
        onPointerMove={(e) => {
          const box = e.currentTarget.getBoundingClientRect();
          e.currentTarget.style.transform = "rotateY(" + ((e.clientX - box.left) / box.width - 0.5) * 10 + "deg)";
        }}
        onPointerLeave={(e) => {
          e.currentTarget.style.transform = "";
        }}
      >
        <a href={item.url} target="_blank" rel="noopener noreferrer">
          LEX.UZ ↗ · {item.heading}
        </a>
        <div>{item.title}</div>
        <p>{highlight?<>{item.text.slice(0,start)}<mark>{highlight}</mark>{item.text.slice(start+highlight.length)}</>:item.text}</p>
      </article>
    </div>
  );
}

function District({ reply, spoken, measures }: { reply: string; spoken?: string; measures?: Measurement[] }) {
  const [selected, setSelected] = useState("");
  const text = normalize(reply);
  const mentioned = useMemo(() => villages.filter((v) => text.includes(normalize(v.name))), [text]);
  const spokenText = normalize(spoken ?? "");
  const lastNamed = mentioned
    .filter((v) => spokenText.includes(normalize(v.name)))
    .sort((a, b) => spokenText.lastIndexOf(normalize(b.name)) - spokenText.lastIndexOf(normalize(a.name)))[0];
  const focus = selected || measures?.[0]?.name || lastNamed?.name || mentioned[0]?.name;
  const values = useMemo(
    () =>
      measures ??
      mentioned
        .flatMap((v) => {
          const row = reply.split(/\n|;/).find((line) => normalize(line).includes(normalize(v.name)));
          if (!row || row.split("%").length !== 2) return [];
          const value = row.match(/(?:^|\s)(\d{1,3}(?:[.,]\d+)?)\s*%/);
          if (!value || mentioned.filter((item) => normalize(row).includes(normalize(item.name))).length !== 1)
            return [];
          const percent = Number(value[1].replace(",", "."));
          return percent <= 100 ? [{ name: v.name, percent }] : [];
        })
        .sort((a, b) => b.percent - a.percent),
    [mentioned, reply, measures],
  );
  return (
    <>
      <strong>
        Xatirchi ·{" "}
        <select aria-label="Mahalla" value={focus || ""} onChange={(e) => setSelected(e.target.value)}>
          <option value="">Auto · {villages.length}</option>
          {villages.map((v) => (
            <option key={v.id} value={v.name}>
              {v.name}
            </option>
          ))}
        </select>
      </strong>
      <div className={styles.data}>
        <MapModel focus={focus || ""} choose={setSelected} values={values} />
        <div>
          {values.length
            ? values.map((row) => (
                <button
                  type="button"
                  key={row.name}
                  aria-pressed={row.name === focus}
                  onClick={() => setSelected(row.name)}
                >
                  {row.name} · {row.percent}%
                  <i style={{ width: Math.min(100, row.percent) + "%" }} />
                </button>
              ))
            : reply}
        </div>
      </div>
    </>
  );
}

export function CouncilOverlay({
  recent,
  brains,
  demoBrief,
  view,
  daily,
  active,
  language,
  reply,
  onSelect,
  citations,
  sourceAnswer,
  spoken,
}: {
  /** The stage already floats the agents' brains with their names: no second list of agents. */
  recent?: boolean;
  brains?: boolean;
  demoBrief?: (map: (rows: Measurement[]) => React.ReactNode) => React.ReactNode;
  view?: import("./presentation").View;
  daily?: (text: string) => void;
  active?: string;
  language: LanguageCode;
  reply: string;
  spoken?: string;
  citations?: StageCitation[];
  sourceAnswer?: string;
  onSelect?: (id: string) => void;
}) {
  const articles = useMemo(() => articlesFor(sourceAnswer ?? "", citations ?? []), [sourceAnswer, citations]);
  const legal = active === "legal_research";
  const district = active === "district" && /xatirchi|хатирчи|khatirchi/i.test(reply + " " + (sourceAnswer ?? ""));
  const current = STAGE_AGENTS.find((a) => a.id === active);
  const documentMode = active === "document" || active === "chancery";
  const briefing = Boolean(demoBrief || daily || (reply && (district || legal || articles.length || documentMode)));
  return (
    <div className={styles.overlay} data-briefing={briefing} data-gesture={legal || district || articles.length ? "point" : "explain"}>
      {briefing && (
        <svg className={styles.ray} data-ray="" aria-hidden="true">
          <path stroke="#7aeaff" strokeWidth="1.4" fill="none" />
          <g>
            <circle r="12" stroke="#ffcf75" fill="none" />
            <circle r="4" fill="#fff" />
          </g>
        </svg>
      )}
      {(!brains || briefing) && <div className={styles.agents}>
        {STAGE_AGENTS.map((agent) => (
          <button
            key={agent.id}
            type="button"
            disabled={!onSelect}
            onClick={() => onSelect?.(agent.id)}
            data-selected={agent === current}
            data-agent-label={agent.id}
            style={{ color: agent.color }}
          >
            <i />
            {agent[language]}
          </button>
        ))}
      </div>}
      {current && (demoBrief || daily || reply) && (
        <section className={styles.holo} data-model={district || articles.length > 0} key={active}>
          {demoBrief ? (
            demoBrief((rows) => <District reply="" measures={rows} />)
          ) : daily ? (
            <Briefing key={view ?? "daily"} view={view} read={daily} t={councilText(language)} map={(rows) => <District reply="" measures={rows} />} />
          ) : articles.length ? (
            <ArticleDeck key={articles.map(a => a.url + a.heading).join("|")} items={articles} spoken={spoken ?? reply} />
          ) : legal ? (
            <LegalPanel language={language} reply={reply} sources={citations ?? []} recent={Boolean(recent)} />
          ) : district ? (
            <District reply={reply} spoken={spoken} />
          ) : documentMode ? (
            <article className={styles.sheet}>
              <strong data-aim="" data-aim-y="0.5">
                {current[language]}
              </strong>
              <p>{reply}</p>
            </article>
          ) : (
            <>
              <strong>{current[language]}</strong>
              <p>{reply}</p>
            </>
          )}
        </section>
      )}
    </div>
  );
}
