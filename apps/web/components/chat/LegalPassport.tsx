"use client";

import type { LegalActPassport, LegalVerification } from "@ezo/shared";
import { AlertTriangle, CheckCircle2, ClipboardList, ExternalLink, MapPin, Scale, ShieldAlert } from "lucide-react";
import Link from "next/link";
import { useI18n } from "@/lib/i18n/context";

type Pick = (uz: string, ru: string, en: string) => string;

function statusOf(act: LegalActPassport, pick: Pick): { label: string; tone: string } {
  switch (act.status) {
    case "in_force":
      return { label: pick("Amalda", "Действует", "In force"), tone: "border-accent/40 bg-accent/10 text-accent" };
    case "repealed":
      return { label: pick("Kuchini yo‘qotgan", "Утратил силу", "Repealed"), tone: "border-danger/40 bg-danger/10 text-danger" };
    case "expired":
      return { label: pick("Muddati tugagan", "Срок истёк", "Expired"), tone: "border-danger/40 bg-danger/10 text-danger" };
    case "not_yet_in_force":
      return { label: pick("Hali kuchga kirmagan", "Ещё не вступил в силу", "Not yet in force"), tone: "border-amber-500/40 bg-amber-500/10 text-amber-500" };
    default:
      return { label: pick("Holati tasdiqlanmagan", "Статус не подтверждён", "Status not confirmed"), tone: "border-line bg-surface-2 text-ink-muted" };
  }
}

function checkOf(act: LegalActPassport, pick: Pick): string {
  const when = act.checked_at ?? act.retrieved_at;
  const at = when ? new Date(when).toLocaleString(undefined, { dateStyle: "short", timeStyle: "short" }) : "";
  switch (act.check) {
    case "fresh":
      return pick(`Shu savol uchun LEX.UZ’dan o‘qildi ${at}`, `Прочитан с LEX.UZ для этого вопроса ${at}`, `Read from LEX.UZ for this question ${at}`);
    case "verified":
      return pick(`LEX.UZ’da hozir qayta tekshirildi, o‘zgarmagan ${at}`, `Перепроверен на LEX.UZ, без изменений ${at}`, `Re-checked on LEX.UZ, unchanged ${at}`);
    case "changed":
      return pick("LEX.UZ’da yangi tahrir topildi va ishlatildi", "На LEX.UZ найдена новая редакция — использована она", "A new edition was found on LEX.UZ and used");
    case "failed":
    case "disabled":
      return pick(`Jonli tekshiruv bo‘lmadi; oxirgi o‘qilgan: ${at}`, `Живая проверка не удалась; последнее чтение: ${at}`, `Live check failed; last read: ${at}`);
    default:
      return pick(`Saqlangan matn; oxirgi o‘qilgan: ${at}`, `Сохранённый текст; последнее чтение: ${at}`, `Stored text; last read: ${at}`);
  }
}

/** The legal answer's evidence: each act's passport, the district's clauses and the drafts. */
export function LegalPassport({ data }: { data: LegalVerification }) {
  const { language } = useI18n();
  const pick: Pick = (uz, ru, en) => (language === "ru" ? ru : language === "en" ? en : uz);
  const { acts, clauses, clauses_total, drafts, coverage } = data;
  if (!acts?.length && !clauses && !coverage) return null;
  const fullyCited = coverage && coverage.claims === coverage.cited;

  return (
    <div className="flex flex-col gap-1.5" data-testid="legal-passport">
      {acts?.map((act) => {
        const status = statusOf(act, pick);
        return (
          <div key={act.id} className="rounded-lg border border-line bg-surface-2/60 px-2.5 py-2">
            <div className="flex flex-wrap items-center gap-1.5">
              <Scale size={13} className="text-accent" />
              {act.n ? <span className="text-ink-faint">[{act.n}]</span> : null}
              <b className="text-ink">{[act.number, act.adopted_on ? new Date(act.adopted_on).toLocaleDateString() : null].filter(Boolean).join(" · ")}</b>
              <span className={`rounded-full border px-2 py-0.5 text-[11px] font-medium ${status.tone}`} data-testid="legal-status">
                {status.label}
              </span>
              {act.editions > 1 ? (
                <span className="text-ink-muted">{pick(`${act.editions} tahrir saqlangan`, `${act.editions} редакции сохранено`, `${act.editions} editions stored`)}</span>
              ) : null}
            </div>
            <p className="mt-0.5 line-clamp-2 text-ink-muted">{act.title}</p>
            <p className="mt-0.5 flex flex-wrap items-center gap-1 text-ink-faint">
              {checkOf(act, pick)}
              <a href={act.url} target="_blank" rel="noopener noreferrer" className="inline-flex items-center gap-0.5 text-accent hover:underline">
                LEX.UZ <ExternalLink size={11} />
              </a>
            </p>
            {act.comparison && (
              <details className="mt-2 rounded-lg border border-line p-2" open>
                <summary className="cursor-pointer font-medium text-ink">
                  {pick("Saqlangan tahrirlar farqi", "Различия сохранённых редакций", "Stored edition changes")}
                  {" · "}{act.comparison.before} → {act.comparison.after}
                  {" · "}{act.comparison.rows.length} / {act.comparison.total}
                </summary>
                {!act.comparison.total && <p>{pick("Matn o‘zgarmagan", "Текст не изменился", "Text unchanged")}</p>}
                {act.comparison.rows.map((row, i) => (
                  <div className="mt-2 grid gap-2 break-words sm:grid-cols-2" key={i}>
                    {row.old && <div className="min-w-0 rounded-md bg-danger/10 p-2">
                      <b className="text-danger">− {pick("Avval", "Было", "Before")}</b>
                      <p><del>{row.old}</del></p>
                    </div>}
                    {row.new && <div className="min-w-0 rounded-md bg-accent/10 p-2 sm:col-start-2">
                      <b className="text-accent">+ {pick("Keyin", "Стало", "After")}</b>
                      <p><ins className="no-underline">{row.new}</ins></p>
                    </div>}
                  </div>
                ))}
                <p className="mt-1 text-ink-muted">
                  {pick("Hamroh saqlagan oxirgi ikki nusxadan parchalar. To‘liq matnni LEX.UZ’da tekshiring.",
                    "Выдержки из двух последних сохранённых копий. Полный текст доступен на LEX.UZ.",
                    "Excerpts from the two latest saved copies. Check LEX.UZ for the full text.")}
                </p>
              </details>
            )}
            {act.repeal_notice ? (
              <p className="mt-1 flex items-start gap-1 text-danger">
                <ShieldAlert size={13} className="mt-0.5 shrink-0" /> {act.repeal_notice}
              </p>
            ) : null}
          </div>
        );
      })}

      {clauses ? (
        <details className="rounded-lg border border-line bg-surface-2/60 px-2.5 py-1.5" open={clauses.length > 0 && clauses.length <= 4}>
          <summary className="flex cursor-pointer items-center gap-1.5 text-ink-muted">
            <MapPin size={13} className="text-accent" />
            {pick(
              `Tumanga tegishli bandlar: ${clauses.length} / ${clauses_total ?? "?"}`,
              `Пункты, касающиеся района: ${clauses.length} / ${clauses_total ?? "?"}`,
              `Clauses for the district: ${clauses.length} / ${clauses_total ?? "?"}`,
            )}
          </summary>
          <ol className="mt-1.5 flex flex-col gap-1.5">
            {clauses.map((clause) => (
              <li key={clause.label} className="border-l-2 border-accent/40 pl-2">
                <b>
                  {clause.n ? `[${clause.n}] ` : ""}
                  {clause.label}
                </b>
                <span className="text-ink-faint"> · {clause.reasons.join(", ")}</span>
                <p className="line-clamp-3 text-ink-muted">{clause.excerpt}</p>
                <p className="text-ink-faint">
                  {pick("Mas’ul", "Ответственный", "Responsible")}: {clause.responsible || pick("ko‘rsatilmagan", "не указан", "not named")} ·{" "}
                  {pick("Muddat", "Срок", "Deadline")}: {clause.deadline || pick("ko‘rsatilmagan", "не указан", "not stated")}
                </p>
              </li>
            ))}
          </ol>
        </details>
      ) : null}

      {drafts ? (
        <Link
          href={`/decisions?open=${drafts.decision_id}`}
          className="inline-flex w-fit items-center gap-1.5 rounded-lg border border-accent/40 bg-accent/10 px-2.5 py-1.5 font-medium text-accent hover:bg-accent/15"
          data-testid="legal-drafts"
        >
          <ClipboardList size={13} />
          {pick(
            `${drafts.count} ta topshiriq loyihasi — ko‘rib, ijrochi bilan tasdiqlang`,
            `${drafts.count} проектов поручений — проверьте и подтвердите с исполнителем`,
            `${drafts.count} task drafts — review and confirm with an assignee`,
          )}
        </Link>
      ) : null}

      {coverage ? (
        <p className={`flex flex-wrap items-center gap-1.5 ${fullyCited ? "text-accent" : "text-amber-500"}`} data-testid="legal-coverage">
          {fullyCited ? <CheckCircle2 size={13} /> : <AlertTriangle size={13} />}
          {pick(
            `Huquqiy xulosalar manbasi bilan: ${coverage.cited}/${coverage.claims}`,
            `Правовые выводы с источником: ${coverage.cited}/${coverage.claims}`,
            `Legal statements with a source: ${coverage.cited}/${coverage.claims}`,
          )}
          {coverage.uncited.length ? (
            <span className="text-ink-muted">
              {" · "}
              {pick("Manbasiz: ", "Без источника: ", "No source: ")}
              {coverage.uncited.map((u) => `«${u}»`).join(" ")}
            </span>
          ) : null}
        </p>
      ) : null}
    </div>
  );
}
