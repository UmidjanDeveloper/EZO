import { Activity } from "./Activity";
import { useCallback, useState } from "react";
import { changes, rates, findProject, type View } from "./presentation";
import { RiskTask } from "./RiskTask";
import { api } from "@/lib/api";
import { useApiData } from "@/lib/use-api-data";
import { Reminder, Correction } from "./BriefActions";
import { Downloads } from "./LocalMeeting";
import { compareYears, localDate, priorities, progress } from "./brief";
import styles from "./council.module.css";
import type { CouncilText } from "./council-text";

async function load() {
  const [tasks, appeals, laws, projects, meetings, totals, tracked] = await Promise.allSettled([
    api.govTasks(),
    api.appeals(),
    api.decisions({ important: true, status: "new" }),
    api.districtProjects(),
    api.meetings(),
    api.briefTotals(),
    api.decisions({ status: "analysed" }),
  ]);
  return {
    tracked:
      tracked.status === "fulfilled"
        ? tracked.value.items.filter((l) => l.source === "lexuz" && l.assignments.some((a) => a.for_us))
        : null,
    totals: totals.status === "fulfilled" ? totals.value : null,
    tasks: tasks.status === "fulfilled" ? tasks.value : null,
    appeals: appeals.status === "fulfilled" ? appeals.value.filter((a) => a.state === "overdue") : null,
    laws: laws.status === "fulfilled" ? laws.value.items.filter((d) => d.source === "lexuz") : null,
    projects: projects.status === "fulfilled" ? projects.value.filter((p) => p.status === "active") : null,
    meetings: meetings.status === "fulfilled" ? meetings.value : null,
  };
}

type Measures = ReturnType<typeof progress>;
type Props = {
  view?: View;
  map: (values: Measures) => React.ReactNode;
  read: (line: string) => void;
  t: CouncilText;
};

function Project({ id, map, t, view }: Pick<Props, "view" | "map" | "t"> & { id: string }) {
  const { data, error } = useApiData(useCallback(() => api.districtProject(id), [id]));
  if (!data) return <div>{error ? t.brief.projectFailed : t.brief.projectLoading}</div>;
  const unemployment =
    view === "unemployment" || (view !== "budget" && data.project.has_unemployment && !data.people.length);
  const rows = unemployment ? rates(data.snapshot) : progress(data.people);
  const trend = unemployment ? changes(data.snapshot) : [];
  const partial = data.snapshot?.tables.some((table) => table.incomplete);
  const stale = Boolean(data.project.last_sync_error);

  const uz = t.locale === "uz-UZ",
    ru = t.locale === "ru-RU";
  const late = data.people.filter((p) => p.behind).sort((a, b) => (a.percent ?? 100) - (b.percent ?? 100));
  const summary = data.summary;
  return (
    <>
      <small>
        {data.project.last_sync_error ? t.brief.syncError : ""}
        {data.snapshot?.source}{" "}
        {data.snapshot?.time ||
          data.snapshot?.observed_on ||
          (!stale && data.project.last_sync_at
            ? new Date(data.project.last_sync_at).toLocaleString(t.locale)
            : data.project.source_kind)}
      </small>
      {partial && <small>{t.brief.partial}</small>}
      {unemployment ? (
        <strong>{uz ? "Ishsizlik darajasi" : ru ? "Уровень безработицы" : "Unemployment rate"} · %</strong>
      ) : (
        !data.snapshot && (
          <details open={view === "budget"} className={styles.project}>
            <summary>
              {data.project.name} · {summary.percent == null ? "—" : summary.percent + "%"}
            </summary>
            {summary.done.toLocaleString(t.locale)} / {summary.target.toLocaleString(t.locale)} {data.project.unit}
            {summary.percent != null && <i style={{ width: Math.min(100, Math.max(0, summary.percent)) + "%" }} />}
          </details>
        )
      )}
      {rows.length ? (
        <>
          {map(rows)}
          <small>
            {uz ? "Xaritaga mos mahallalar" : ru ? "На карте" : "Mapped areas"} · {rows.length}
          </small>
        </>
      ) : unemployment ? (
        <p>
          {uz
            ? "Mahalla va ishsizlik foizi ko‘rsatilgan yagona jadval topilmadi."
            : ru
              ? "Нет однозначной таблицы безработицы по махаллям."
              : "No unambiguous unemployment rates by area."}
        </p>
      ) : (
        !data.snapshot && <div>{t.brief.noMahallaRows}</div>
      )}
      {trend.length > 0 && (
        <details open>
          <summary>
            {data.snapshot?.previous?.observed_on} → {data.snapshot?.observed_on} ·{" "}
            {uz ? "foiz punkt" : ru ? "п. п." : "pp"}
          </summary>
          {trend.map((item) => (
            <div key={item.name} className="flex justify-between">
              <span>{item.name}</span>
              <b className={item.delta > 0 ? "text-amber-300" : item.delta < 0 ? "text-teal-300" : ""}>
                {item.delta > 0 ? "+" : ""}
                {item.delta}
              </b>
            </div>
          ))}
        </details>
      )}
      {!unemployment && late.length > 0 && (
        <section>
          <strong>
            {uz ? "Rejadan ortda" : ru ? "Отставание от плана" : "Behind schedule"} · {late.length}
          </strong>
          {late.slice(0, 5).map((p) => (
            <div key={p.member_id}>
              {p.area} · {p.name} · {p.done} / {p.target} {data.project.unit}
            </div>
          ))}
          {!stale && <RiskTask key={id} project={data.project.name} people={late} t={t} />}
        </section>
      )}
      {data.snapshot?.indicators.map((i) => (
        <div className={styles.project} key={i.key}>
          {i.name} · {i.value.toLocaleString(t.locale)} {i.unit}
          {["foiz", "%"].includes(i.unit) && <i style={{ width: Math.min(100, Math.max(0, i.value)) + "%" }} />}
        </div>
      ))}
    </>
  );
}

export function Briefing({ map, read, t, view }: Props) {
  const { data, error } = useApiData(load);
  const [choice, setProject] = useState<string | null>(null);
  const [tab, setTab] = useState(
    view === "meetings" ? 3 : view === "laws" ? 2 : view && !["compare", "tasks"].includes(view) ? 1 : 0,
  );
  if (!data) return <div>{error ? t.brief.failed : t.brief.loading}</div>;
  const project = choice ?? (view ? findProject(view, data.projects ?? []) : undefined) ?? "";
  const day = data.totals?.day ?? localDate();
  const tasks = data.tasks && priorities(data.tasks, day);
  const overdue = data.totals?.overdue ?? tasks?.filter((task) => task.due_on! < day).length;
  const due = data.totals?.due ?? tasks?.filter((task) => task.due_on === day).length;
  const appeals = data.totals?.appeals ?? data.appeals?.length;
  const report = [
    !data.totals && t.brief.report.noTotals,
    data.totals?.agenda && t.brief.report.agenda(data.totals.agenda.length),
    overdue != null && t.brief.report.tasks(overdue, due),
    appeals != null && t.brief.report.appeals(appeals),
    data.laws && t.brief.report.laws(data.laws.length),
    data.projects && t.brief.report.projects(data.projects.length),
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
  const tabs = t.brief.tabs;
  return (
    <div className={styles.brief}>
      <header>
        <strong data-aim="" data-aim-x="0" data-aim-y="-0.2">
          {t.brief.title}
        </strong>{" "}
        {day}
        <button type="button" disabled={!report} onClick={() => read(report)}>
          {t.brief.listen}
        </button>
      </header>
      <nav>
        {tabs.map((title, i) => (
          <button type="button" key={title} aria-pressed={tab === i} onClick={() => setTab(i)}>
            {title}
          </button>
        ))}
      </nav>
      {Object.values(data).includes(null) && <small>{t.brief.partial}</small>}
      {tab === 0 && (
        <>
          <div className={styles.metrics}>
            {[
              [t.brief.overdue, overdue],
              [t.brief.today, due],
              [t.brief.lateAppeals, appeals],
            ].map(([label, n]) => (
              <div key={label}>
                {label}
                <b>{n ?? "—"}</b>
              </div>
            ))}
          </div>
          {years.length > 0 && (
            <details open={view === "compare"}>
              <summary>{t.brief.sinceJanuary}</summary>
              {years.map((y) => (
                <div className={styles.project} key={y.year}>
                  {y.year} · {t.brief.count(y.total)}
                  <i style={{ width: (100 * y.total) / Math.max(1, ...years.map((x) => x.total)) + "%" }} />
                </div>
              ))}
            </details>
          )}
          {tasks?.map((task) => (
            <section key={task.id}>
              <time>{task.due_on}</time>
              {task.number} · {task.title}
              <small>{task.assignee || t.brief.noAssignee}</small>
              {task.assignee && <Reminder id={task.id} t={t} />}
            </section>
          ))}
          {data.tasks?.length === 500 && <small>{t.brief.first500}</small>}
          {data.appeals?.map((a) => (
            <section key={a.id}>
              <time>{a.due_on}</time>
              {t.brief.appeal} {a.number} · {a.assignee}
            </section>
          ))}
        </>
      )}
      {tab === 1 && (
        <>
          {!project && view === "risk" && data.projects && (
            <p>
              {t.locale === "uz-UZ"
                ? "Rejadan ortda qolgan mas’ullar qayd etilmadi."
                : t.locale === "ru-RU"
                  ? "Отставания от плана не зарегистрированы."
                  : "No recorded delays in the project plans."}
            </p>
          )}
          {!project && (view === "unemployment" || view === "budget") && (
            <p>
              {t.locale === "uz-UZ"
                ? "Aniq manba topilmadi. Tegishli loyihani tanlang."
                : t.locale === "ru-RU"
                  ? "Уточните источник. Выберите проект."
                  : "No unique source. Select the relevant project."}
            </p>
          )}
          <select aria-label={t.brief.project} value={project} onChange={(e) => setProject(e.target.value)}>
            <option value="">
              {t.brief.activeProjects} · {data.projects?.length ?? "—"}
            </option>
            {data.projects?.map((p) => (
              <option key={p.id} value={p.id}>
                {p.name}
              </option>
            ))}
          </select>
          {project ? (
            <Project view={view} key={project} id={project} map={map} t={t} />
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
          ? t.brief.noLaws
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
      {tab === 2 &&
        data.tracked?.map((l) => (
          <section key={l.id}>
            {/^https:\/\/(www\.)?lex\.uz\//i.test(l.url) ? (
              <a target="_blank" rel="noopener noreferrer" href={l.url}>
                {l.title} ↗
              </a>
            ) : (
              l.title
            )}
            {l.assignments
              .filter((a) => a.for_us)
              .map((a, i) => {
                const task = data.tasks?.find((task) => task.id === a.task_id);
                return (
                  <div key={i}>
                    {task?.status === "done"
                      ? "✓"
                      : task?.status === "open"
                        ? "○"
                        : task?.status === "cancelled"
                          ? "×"
                          : "—"}{" "}
                    {a.title} · {task?.assignee || a.responsible} · {task?.due_on || a.due_on || a.deadline_text}{" "}
                    {task?.number}
                  </div>
                );
              })}
          </section>
        ))}
      {tab === 3 && data.totals?.agenda && (
        <section>
          <strong>{t.brief.report.agenda(data.totals.agenda.length)}</strong>
          {data.totals.agenda.map((event) => (
            <div key={event.id}>
              <time>{event.time || "—"}</time> {event.title} · {event.place}
            </div>
          ))}
        </section>
      )}
      {tab === 3 &&
        (data.meetings?.length === 0
          ? t.brief.noMinutes
          : data.meetings?.map((m) => (
              <section key={m.id}>
                <time>{m.held_on}</time>
                {m.title}
                {m.minutes_artifact_id && <Downloads id={m.minutes_artifact_id} t={t} />}
                {data.tasks
                  ?.filter((task) => task.meeting_id === m.id)
                  .map((task) => (
                    <div key={task.id}>
                      {task.status === "done" ? "✓" : task.status === "cancelled" ? "×" : "○"} {task.title} ·{" "}
                      {task.assignee} {task.due_on}
                      {task.status === "open" && task.assignee && <Reminder id={task.id} t={t} />}
                    </div>
                  ))}
              </section>
            )))}
      <Correction t={t} />
      <Activity t={t} />
    </div>
  );
}
