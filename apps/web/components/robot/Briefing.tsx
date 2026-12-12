import { useCallback, useState } from "react";
import { api } from "@/lib/api";
import { useApiData } from "@/lib/use-api-data";
import { Reminder, Correction } from "./BriefActions";
import { Downloads } from "./LocalMeeting";
import { compareYears, localDate, priorities, progress } from "./brief";
import styles from "./council.module.css";

async function load() {
  const [tasks, appeals, laws, projects, meetings, totals] = await Promise.allSettled([
    api.govTasks(),
    api.appeals(),
    api.decisions({ important: true, status: "new" }),
    api.districtProjects(),
    api.meetings(),
    api.briefTotals(),
  ]);
  return {
    totals: totals.status === "fulfilled" ? totals.value : null,
    tasks: tasks.status === "fulfilled" ? tasks.value : null,
    appeals: appeals.status === "fulfilled" ? appeals.value.filter((a) => a.state === "overdue") : null,
    laws: laws.status === "fulfilled" ? laws.value.items.filter((d) => d.source === "lexuz") : null,
    projects: projects.status === "fulfilled" ? projects.value.filter((p) => p.status === "active") : null,
    meetings: meetings.status === "fulfilled" ? meetings.value : null,
  };
}

type Measures = ReturnType<typeof progress>;
type Props = { map: (values: Measures) => React.ReactNode; read: (line: string) => void };

function Project({ id, map }: Pick<Props, "map"> & { id: string }) {
  const { data, error } = useApiData(useCallback(() => api.districtProject(id), [id]));
  if (!data) return <div>{error ? "Loyiha ochilmadi" : "Yuklanmoqda…"}</div>;
  const rows = progress(data.people);
  return (
    <>
      <small>
        {data.project.last_sync_error ? "Sinxronlashda xato · " : ""}
        {data.project.last_sync_at
          ? new Date(data.project.last_sync_at).toLocaleString("uz-UZ")
          : data.project.source_kind}
      </small>
      {rows.length ? map(rows) : <div>Mahalla kesimidagi reja va ijro topilmadi.</div>}
      {data.snapshot?.indicators.map((i) => (
        <div className={styles.project} key={i.key}>
          {i.name} · {i.value.toLocaleString("uz-UZ")} {i.unit}
          {["foiz", "%"].includes(i.unit) && <i style={{ width: Math.min(100, Math.max(0, i.value)) + "%" }} />}
        </div>
      ))}
    </>
  );
}

export function Briefing({ map, read }: Props) {
  const { data, error } = useApiData(load);
  const [project, setProject] = useState("");
  const [tab, setTab] = useState(0);
  if (!data) return <div>{error ? "Brifing ochilmadi" : "Ma’lumotlar tekshirilmoqda…"}</div>;
  const day = data.totals?.day ?? localDate();
  const tasks = data.tasks && priorities(data.tasks, day);
  const overdue = data.totals?.overdue ?? tasks?.filter((t) => t.due_on! < day).length;
  const due = data.totals?.due ?? tasks?.filter((t) => t.due_on === day).length;
  const appeals = data.totals?.appeals ?? data.appeals?.length;
  const report = [
    !data.totals && "Umumiy hisob ochilmadi, faqat yuklangan ro‘yxat bo‘yicha.",
    overdue != null && "Muddati o‘tgan topshiriqlar " + overdue + " ta. Bugun muddati tugaydiganlar " + due + " ta.",
    appeals != null && "Kechikkan murojaatlar " + appeals + " ta.",
    data.laws && "Yangi muhim hujjatlar " + data.laws.length + " ta.",
    data.projects && "Faol loyihalar " + data.projects.length + " ta.",
  ]
    .filter(Boolean)
    .join(" ");
  const year = Number(day.slice(0, 4));
  const years = data.totals
    ? [
        { year: year - 1, total: data.totals.previous },
        { year, total: data.totals.current },
      ]
    : data.tasks
      ? compareYears(data.tasks, day)
      : [];
  const tabs = ["Ijro", "Loyihalar", "Lex.uz", "Yig‘ilishlar"];
  return (
    <div className={styles.brief}>
      <header>
        <strong data-aim="" data-aim-x="0" data-aim-y="-0.2">
          Kunlik brifing
        </strong>{" "}
        {day}
        <button type="button" disabled={!report} onClick={() => read(report)}>
          ▶ Tinglash
        </button>
      </header>
      <nav>
        {tabs.map((title, i) => (
          <button type="button" key={title} aria-pressed={tab === i} onClick={() => setTab(i)}>
            {title}
          </button>
        ))}
      </nav>
      {Object.values(data).includes(null) && (
        <small>Ba’zi manbalar ochilmadi. Faqat olingan natijalar ko‘rsatilgan.</small>
      )}
      {tab === 0 && (
        <>
          <div className={styles.metrics}>
            {[
              ["Kechikkan", overdue],
              ["Bugun", due],
              ["Murojaat · kech", appeals],
            ].map(([label, n]) => (
              <div key={label}>
                {label}
                <b>{n ?? "—"}</b>
              </div>
            ))}
          </div>
          {years.length > 0 && (
            <details>
              <summary>Yil boshidan bajarilganlar · bir xil davr</summary>
              {years.map((y) => (
                <div className={styles.project} key={y.year}>
                  {y.year} · {y.total} ta
                  <i style={{ width: (100 * y.total) / Math.max(1, ...years.map((x) => x.total)) + "%" }} />
                </div>
              ))}
            </details>
          )}
          {tasks?.map((t) => (
            <section key={t.id}>
              <time>{t.due_on}</time>
              {t.number} · {t.title}
              <small>{t.assignee || "Mas’ul belgilanmagan"}</small>
              {t.assignee && <Reminder id={t.id} />}
            </section>
          ))}
          {data.tasks?.length === 500 && <small>Ro‘yxatda dastlabki 500 ta yozuv ko‘rsatilgan.</small>}
          {data.appeals?.map((a) => (
            <section key={a.id}>
              <time>{a.due_on}</time>Murojaat {a.number} · {a.assignee}
            </section>
          ))}
        </>
      )}
      {tab === 1 && (
        <>
          <select aria-label="Loyiha" value={project} onChange={(e) => setProject(e.target.value)}>
            <option value="">Faol loyihalar · {data.projects?.length ?? "—"}</option>
            {data.projects?.map((p) => (
              <option key={p.id} value={p.id}>
                {p.name}
              </option>
            ))}
          </select>
          {project ? (
            <Project key={project} id={project} map={map} />
          ) : (
            data.projects?.map((p) => (
              <button type="button" className={styles.project} key={p.id} onClick={() => setProject(p.id)}>
                {p.name} · {p.summary?.percent != null ? p.summary.percent + "%" : "—"}
                <i style={{ width: Math.min(100, p.summary?.percent ?? 0) + "%" }} />
              </button>
            ))
          )}
        </>
      )}
      {tab === 2 &&
        (data.laws?.length === 0
          ? "Yangi muhim hujjat yo‘q"
          : data.laws?.map((l) => (
              <section key={l.id}>
                {/^https:\/\/(www\.)?lex\.uz\//i.test(l.url) ? (
                  <a target="_blank" rel="noopener noreferrer" href={l.url}>
                    {l.title} ↗
                  </a>
                ) : (
                  l.title
                )}
                <small>
                  {l.adopted_on} · {l.issuer}
                </small>
              </section>
            )))}
      {tab === 3 &&
        (data.meetings?.length === 0
          ? "Bayonnoma topilmadi"
          : data.meetings?.map((m) => (
              <section key={m.id}>
                <time>{m.held_on}</time>
                {m.title}
                {m.minutes_artifact_id && <Downloads id={m.minutes_artifact_id} />}
                {data.tasks
                  ?.filter((t) => t.meeting_id === m.id)
                  .map((t) => (
                    <div key={t.id}>
                      {t.status === "done" ? "✓" : t.status === "cancelled" ? "×" : "○"} {t.title} · {t.assignee}{" "}
                      {t.due_on}
                      {t.status === "open" && t.assignee && <Reminder id={t.id} />}
                    </div>
                  ))}
              </section>
            )))}
      <Correction />
    </div>
  );
}
