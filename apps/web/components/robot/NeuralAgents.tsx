import type { LanguageCode } from "@ezo/shared";
import type { RefObject } from "react";

export const STAGE_AGENTS = [
  { id: "research", color: "#71d0ff", uz: "Tadqiqot", en: "Research", ru: "Поиск" },
  { id: "document", color: "#9c9bff", uz: "Hujjatlar", en: "Documents", ru: "Документы" },
  { id: "chancery", color: "#5fe5c3", uz: "Devonxona", en: "Chancery", ru: "Канцелярия" },
  { id: "district", color: "#ffc36e", uz: "Tuman tahlili", en: "District", ru: "Район" },
  { id: "legal_research", color: "#86b5ff", uz: "Huquqiy izlanish", en: "Legal research", ru: "Право" },
  { id: "telegram", color: "#ec8fc4", uz: "Telegram", en: "Telegram", ru: "Telegram" },
] as const;

/**
 * The agents' names. With the 3D stage the brains are drawn in WebGL and each label follows its
 * brain (the draw loop moves the elements in `labels`); without WebGL a flat brain icon stands in.
 */
export function NeuralAgents({ active, language, labels, live }: { active?: string; language: LanguageCode; labels: RefObject<(HTMLDivElement | null)[]>; live: boolean }) {
  return <div className="pointer-events-none absolute inset-0">
    {STAGE_AGENTS.map((agent, index) => {
      const selected = agent.id === active;
      return <div key={agent.id} ref={el => { labels.current[index] = el; }} data-agent-label={agent.id}
        className="absolute flex -translate-x-1/2 flex-col items-center whitespace-nowrap text-center text-[10px] font-semibold tracking-wide transition-[opacity,text-shadow] duration-500 sm:text-xs"
        style={{ left: `${index % 2 ? 87 : 13}%`, top: `${14 + Math.floor(index / 2) * 22}%`, color: agent.color, opacity: selected ? 1 : 0.7,
          textShadow: selected ? `0 0 12px ${agent.color}` : undefined }}>
        {!live && <span className="mb-1 block h-8 w-14 sm:h-14 sm:w-24" style={{ background: "currentColor", mask: "url(/humanoid/brain.svg) center / contain no-repeat" }} />}
        <span className="rounded-full border bg-[#030a18]/60 px-2 py-0.5 backdrop-blur-sm" style={{ borderColor: `${agent.color}55` }}>{agent[language]}</span>
      </div>;
    })}
  </div>;
}
