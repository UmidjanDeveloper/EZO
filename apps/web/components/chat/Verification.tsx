"use client";

import type { AnswerVerification } from "@ezo/shared";
import { AlertTriangle, CheckCircle2, GitBranch, XCircle } from "lucide-react";
import { useI18n } from "@/lib/i18n/context";
import { LegalPassport } from "./LegalPassport";

const AGENTS: Record<string, [string, string, string]> = {
  research: ["Tadqiqot", "Исследование", "Research"],
  legal_research: ["Huquqiy tadqiqot", "Правовой анализ", "Legal research"],
  decisions: ["Yangi qarorlar", "Новые решения", "New decisions"],
  chancery: ["Devonxona", "Канцелярия", "Office"],
  district: ["Tuman markazi", "Районный центр", "District"],
};

/** How the answer was built (parts in parallel) and checked (figures, conflicts). */
export function Verification({ data }: { data: AnswerVerification }) {
  const { language } = useI18n();
  const pick = (uz: string, ru: string, en: string) => (language === "ru" ? ru : language === "en" ? en : uz);
  const name = (agent: string) => {
    const names = AGENTS[agent];
    return names ? pick(...names) : agent;
  };
  const { parts, facts, conflicts, legal } = data;
  if (!parts?.length && !facts && !conflicts?.length && !legal) return null;
  const allSupported = facts && facts.unsupported.length === 0;

  return (
    <div className="mt-2 flex flex-col gap-1.5 text-xs" data-testid="answer-verification">
      {legal ? <LegalPassport data={legal} /> : null}
      {parts?.length ? (
        <details className="rounded-lg border border-line bg-surface-2/60 px-2.5 py-1.5">
          <summary className="flex cursor-pointer items-center gap-1.5 text-ink-muted">
            <GitBranch size={13} className="text-accent" />
            {pick(
              `Tahlil: ${parts.length} qism parallel bajarildi`,
              `Анализ: ${parts.length} части параллельно`,
              `Analysis: ${parts.length} parts in parallel`,
            )}
          </summary>
          <ol className="mt-1.5 flex flex-col gap-1">
            {parts.map((part, index) => (
              <li key={index} className="flex items-start gap-1.5">
                {part.ok === false ? (
                  <XCircle size={13} className="mt-0.5 shrink-0 text-danger" />
                ) : (
                  <CheckCircle2 size={13} className="mt-0.5 shrink-0 text-accent" />
                )}
                <span>
                  <b>{name(part.agent)}</b> · {part.question}
                  {part.ok === false
                    ? ` · ${pick("bajarilmadi", "не выполнено", "not finished")}`
                    : part.seconds != null
                      ? ` · ${part.seconds}s · ${part.sources ?? 0} ${pick("manba", "ист.", "sources")}`
                      : ""}
                </span>
              </li>
            ))}
          </ol>
        </details>
      ) : null}

      {facts ? (
        <p
          className={`flex flex-wrap items-center gap-1.5 ${allSupported ? "text-accent" : "text-amber-500"}`}
          data-testid="fact-check"
        >
          {allSupported ? <CheckCircle2 size={13} /> : <AlertTriangle size={13} />}
          {pick(
            `Raqamlar tekshirildi: ${facts.supported}/${facts.checked} manbada bor`,
            `Цифры проверены: ${facts.supported}/${facts.checked} есть в источниках`,
            `Figures checked: ${facts.supported}/${facts.checked} found in the sources`,
          )}
          {facts.unsupported.length ? (
            <span className="text-ink-muted">
              {" · "}
              {pick(
                "Manbada aynan shunday raqam yo‘q (hisoblangan yoki tekshirilmagan bo‘lishi mumkin): ",
                "В источниках нет такой цифры (возможно, расчётная или непроверенная): ",
                "Not found as written in the sources (may be calculated or unchecked): ",
              )}
              {facts.unsupported.join(", ")}
            </span>
          ) : null}
        </p>
      ) : null}

      {conflicts?.map((conflict, index) => (
        <p key={index} className="flex flex-wrap items-center gap-1.5 text-amber-500" data-testid="source-conflict">
          <AlertTriangle size={13} />
          {pick("Manbalar bir-biriga zid", "Источники расходятся", "Sources disagree")}: {conflict.question}
          <span className="text-ink-muted">
            {conflict.readings.map((r) => `[${r.n}] ${r.site} — ${r.figure}`).join(" · ")}
          </span>
        </p>
      ))}
    </div>
  );
}
