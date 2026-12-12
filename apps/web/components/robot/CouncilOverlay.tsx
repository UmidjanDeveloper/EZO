import { useState, useEffect, useRef, useMemo } from "react";
import type { LanguageCode } from "@ezo/shared";
import villages from "../../lib/geo/xatirchi-villages.json";
import { STAGE_AGENTS } from "./NeuralAgents";
import { articlesFor, articleNumbers, type Article, type StageCitation } from "./articles";
import styles from "./council.module.css";

function normalize(text: string) {
  return text.toLowerCase().replace(/[‘’ʻʼ`]/g, "'");
}

function MapModel({ focus, choose }: { focus: string; choose: (name: string) => void }) {
  const canvas = useRef<HTMLCanvasElement>(null);
  const model = useRef<ReturnType<typeof import("./district-mesh").mountDistrict> | null>(null);
  const current = useRef(focus);
  const [fallback, setFallback] = useState(false);
  useEffect(() => {
    current.current = focus;
    model.current?.focus(focus);
  }, [focus]);
  useEffect(() => {
    let cancelled = false;
    void import("./district-mesh")
      .then(({ mountDistrict }) => {
        if (cancelled || !canvas.current) return;
        model.current = mountDistrict(canvas.current, choose);
        model.current.focus(current.current);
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
    <canvas aria-label="Xatirchi 3D" ref={canvas} onPointerMove={(e) => e.stopPropagation()} />
  );
}

function ArticleDeck({ items, spoken }: { items: Article[]; spoken: string }) {
  const [manual, setManual] = useState<number | null>(null);
  const number = articleNumbers(spoken).at(-1);
  const automatic = items.findIndex((a) => a.heading === number + "-modda");
  const index = Math.min(items.length - 1, manual ?? Math.max(0, automatic));
  const item = items[index];
  return (
    <div className={styles.deck} onPointerMove={(e) => e.stopPropagation()}>
      <nav>
        {items.map((article, i) => (
          <button type="button" key={i} aria-pressed={index === i} onClick={() => setManual(i)}>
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
        <p>{item.text}</p>
      </article>
    </div>
  );
}

function District({ reply }: { reply: string }) {
  const [selected, setSelected] = useState("");
  const text = normalize(reply);
  const mentioned = villages.filter((v) => text.includes(normalize(v.name)));
  const focus = selected || mentioned[0]?.name;
  const values = mentioned.flatMap((v) => {
    const row = reply.split(/\n|;/).find((line) => normalize(line).includes(normalize(v.name)));
    if (!row || row.split("%").length !== 2) return [];
    const value = row.match(/(?:^|\s)(\d{1,3}(?:[.,]\d+)?)\s*%/);
    if (!value || mentioned.filter((item) => normalize(row).includes(normalize(item.name))).length !== 1) return [];
    const percent = Number(value[1].replace(",", "."));
    return percent <= 100 ? [{ name: v.name, percent }] : [];
  });
  return (
    <>
      <strong>
        Xatirchi ·{" "}
        <select aria-label="Mahalla" value={focus || ""} onChange={(e) => setSelected(e.target.value)}>
          <option value="">{villages.length}</option>
          {villages.map((v) => (
            <option key={v.id} value={v.name}>
              {v.name}
            </option>
          ))}
        </select>
      </strong>
      <div className={styles.data}>
        <MapModel focus={focus || ""} choose={setSelected} />
        <div>
          {values.length
            ? values.map((row) => (
                <button type="button" key={row.name} onClick={() => setSelected(row.name)}>
                  {row.name} · {row.percent}%<i style={{ width: row.percent + "%" }} />
                </button>
              ))
            : reply}
        </div>
      </div>
    </>
  );
}

export function CouncilOverlay({
  active,
  language,
  reply,
  onSelect,
  citations,
  sourceAnswer,
  spoken,
}: {
  active?: string;
  language: LanguageCode;
  reply: string;
  spoken?: string;
  citations?: StageCitation[];
  sourceAnswer?: string;
  onSelect?: (id: string) => void;
}) {
  const articles = useMemo(() => articlesFor(sourceAnswer ?? "", citations ?? []), [sourceAnswer, citations]);
  const district = active === "district" && /xatirchi|хатирчи|khatirchi/i.test(reply + " " + (sourceAnswer ?? ""));
  const current = STAGE_AGENTS.find((a) => a.id === active);
  return (
    <div className={styles.overlay}>
      <div className={styles.agents}>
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
      </div>
      {current && reply && (
        <section className={styles.holo} data-model={district || articles.length > 0} key={active}>
          {articles.length ? (
            <ArticleDeck items={articles} spoken={spoken ?? reply} />
          ) : district ? (
            <District reply={reply} />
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
