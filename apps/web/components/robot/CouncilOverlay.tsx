import { useState } from "react";
import type { LanguageCode } from "@ezo/shared";
import villages from "../../lib/geo/xatirchi-villages.json";
import { STAGE_AGENTS } from "./NeuralAgents";
import styles from "./council.module.css";

function normalize(text: string) {
  return text.toLowerCase().replace(/[‘’ʻʼ`]/g, "'");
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
      <strong>Xatirchi · {focus || villages.length}</strong>
      <div className={styles.data}>
        <svg viewBox="278 -12 1085 780" aria-label="Xatirchi" role="group">
          {villages.map((v) => (
            <path
              key={v.id}
              d={v.d}
              fill={focus === v.name ? "#ffcf79" : mentioned.includes(v) ? "#48defd" : "#145e76"}
              stroke="#86eeff"
              strokeWidth="3"
              role="button"
              aria-label={v.name}
              tabIndex={0}
              onKeyDown={(event) => {
                if (event.key === "Enter" || event.key === " ") {
                  event.preventDefault();
                  setSelected(v.name);
                }
              }}
              onClick={() => setSelected(v.name)}
            >
              <title>{v.name}</title>
            </path>
          ))}
        </svg>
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
}: {
  active?: string;
  language: LanguageCode;
  reply: string;
  onSelect?: (id: string) => void;
}) {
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
        <section className={styles.holo} key={active}>
          {active === "district" && /xatirchi|хатирчи|khatirchi/i.test(reply) ? (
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
