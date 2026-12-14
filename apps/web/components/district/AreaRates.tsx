import { useState, useMemo } from "react";
import { api } from "@/lib/api";
import { useI18n } from "@/lib/i18n/context";
import { saveBlob } from "@/lib/download";
import { localDate } from "../robot/brief";
import { areaCount, areaTemplate, parseAreas } from "./area-rates";

export function AreaRates({ id, onSaved }: { id: string; onSaved: () => void }) {
  const { language } = useI18n();
  const l = (uz: string, ru: string, en: string) => ({ uz, ru, en })[language];
  const [source, setSource] = useState("");
  const [date, setDate] = useState("");
  const [csv, setCsv] = useState("");
  const [message, setMessage] = useState("");
  const [busy, setBusy] = useState(false);
  const { areas, errors } = useMemo(() => parseAreas(csv), [csv]);
  const badFile = l(
    "UTF-8 CSV faylni tekshiring. Maksimal hajm 64 KB.",
    "Проверьте CSV в UTF-8 до 64 КБ.",
    "Check the UTF-8 CSV file, up to 64 KB.",
  );
  const input = "w-full rounded-lg border border-line bg-bg px-3 py-2";
  const title = l("Mahallalar bo‘yicha ishsizlik", "Безработица по махаллям", "Unemployment by area");
  return (
    <details className="my-4 rounded-xl border border-line p-4 text-sm">
      <summary className="cursor-pointer font-medium">{title} · CSV / Excel</summary>
      <form
        className="mt-3 grid gap-3"
        onSubmit={async (e) => {
          e.preventDefault();
          if (
            !areas.length ||
            busy ||
            errors.length ||
            !window.confirm(
              [
                title,
                source,
                date,
                areas.length + " / " + areaCount,
                l(
                  "Joriy jadval yangilanadi. Tasdiqlaysizmi?",
                  "Обновить текущую таблицу?",
                  "Replace the current table?",
                ),
              ].join("\n"),
            )
          )
            return;
          setBusy(true);
          try {
            await api.importAreaRates(id, { source: source.trim(), observed_on: date, areas, confirmed: true });
            setCsv("");
            setMessage(l("Saqlandi", "Сохранено", "Saved") + " · " + areas.length);
            onSaved();
          } catch (e) {
            setMessage(e instanceof Error ? e.message : String(e));
          } finally {
            setBusy(false);
          }
        }}
      >
        <p>
          {l(
            "Namunani to‘ldiring yoki Excel’dan ikki ustunni nusxalang. Bo‘sh kataklar hisobga olinmaydi.",
            "Заполните шаблон или вставьте два столбца из Excel. Пустые значения пропускаются.",
            "Fill the template or paste two columns from Excel. Blank values are skipped.",
          )}
        </p>
        <button
          className="justify-self-start underline"
          type="button"
          onClick={() => saveBlob(new Blob([areaTemplate], { type: "text/csv;charset=utf-8" }), "Xatirchi.csv")}
        >
          ↓ {l("Namuna", "Шаблон", "Template")} · {areaCount}
        </button>
        <label>
          {l("Manba", "Источник", "Source")}
          <input
            className={input}
            value={source}
            onChange={(e) => setSource(e.target.value)}
            minLength={2}
            maxLength={120}
            required
          />
        </label>
        <label>
          {l("Hisobot sanasi", "Дата отчёта", "Reporting date")}
          <input
            type="date"
            className={input}
            value={date}
            max={localDate()}
            onChange={(e) => setDate(e.target.value)}
            required
          />
        </label>
        <input
          aria-label="CSV"
          type="file"
          accept=".csv,.tsv"
          disabled={busy}
          onChange={async (e) => {
            const file = e.target.files?.[0];
            e.target.value = "";
            if (!file) return;
            setCsv("");
            setMessage("");
            setBusy(true);
            try {
              if (file.size > 65536) throw Error();
              setCsv(new TextDecoder("utf-8", { fatal: true }).decode(await file.arrayBuffer()));
            } catch {
              setMessage(badFile);
            } finally {
              setBusy(false);
            }
          }}
        />
        <textarea
          aria-label={title}
          placeholder="Mahalla;Ishsizlik %"
          rows={5}
          maxLength={65536}
          value={csv}
          disabled={busy}
          className={input}
          onChange={(e) => {
            setCsv(e.target.value);
            setMessage("");
          }}
        />
        <div>
          {areas.length} / {areaCount}{" "}
          {errors.length > 0 && (
            <span role="alert" className="text-danger">
              {l("Xato qatorlar", "Ошибки в строках", "Invalid rows")} · {errors.slice(0, 12).join(", ")}
            </span>
          )}
        </div>
        <button
          disabled={busy || !areas.length || !!errors.length || source.trim().length < 2}
          className="rounded-lg bg-teal-700 p-2 text-white disabled:opacity-40"
        >
          {l("Tekshirish va saqlash", "Проверить и сохранить", "Review and save")}
        </button>
        <div role="status">{message}</div>
      </form>
    </details>
  );
}
