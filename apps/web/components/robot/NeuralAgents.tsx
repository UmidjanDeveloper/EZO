import type { LanguageCode } from "@ezo/shared";

export const STAGE_AGENTS = [
  { id: "research", color: "#71d0ff", uz: "Tadqiqot", en: "Research", ru: "Поиск" },
  { id: "document", color: "#9c9bff", uz: "Hujjatlar", en: "Documents", ru: "Документы" },
  { id: "chancery", color: "#5fe5c3", uz: "Devonxona", en: "Chancery", ru: "Канцелярия" },
  { id: "district", color: "#ffc36e", uz: "Tuman tahlili", en: "District", ru: "Район" },
  { id: "legal_research", color: "#86b5ff", uz: "Huquqiy izlanish", en: "Legal research", ru: "Право" },
  { id: "telegram", color: "#ec8fc4", uz: "Telegram", en: "Telegram", ru: "Telegram" },
] as const;

export function NeuralAgents({ active, language }: { active?: string; language: LanguageCode }) {
  return <div className="pointer-events-none absolute inset-0">
    {STAGE_AGENTS.map((agent, index) => {
      const selected = agent.id === active;
      return <div key={agent.id} className="absolute flex w-[21%] -translate-y-1/2 flex-col items-center text-center text-[10px] font-medium sm:text-sm"
        style={{ [index % 2 ? "right" : "left"]: "1%", top: (22 + Math.floor(index / 2) * 22) + "%", color: agent.color, opacity: selected ? 1 : 0.63 }}>
        <span className="block h-8 w-14 sm:h-14 sm:w-24" style={{ background: "currentColor", mask: "url(/humanoid/brain.svg) center / contain no-repeat" }} />
        <span>{agent[language]}</span>
        {selected && <span className="absolute top-1/2 h-px w-3/4 bg-current shadow-[0_0_9px_currentColor]" style={{ [index % 2 ? "right" : "left"]: "88%" }} />}
      </div>;
    })}
  </div>;
}
