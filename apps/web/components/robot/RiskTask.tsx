import { useState } from "react";
import type { DistrictPerson, GovTask } from "@ezo/shared";
import { api } from "@/lib/api";
import { Reminder } from "./BriefActions";
import type { CouncilText } from "./council-text";
import { localDate } from "./brief";

export function RiskTask({ project, people, t }: { project: string; people: DistrictPerson[]; t: CouncilText }) {
  const [selected, setSelected] = useState(people[0].member_id);
  const person = people.find((p) => p.member_id === selected) ?? people[0];
  return (
    <>
      <select
        value={person.member_id}
        onChange={(e) => setSelected(e.target.value)}
        aria-label={
          t.locale === "uz-UZ" ? "Mas’ulni tanlash" : t.locale === "ru-RU" ? "Ответственный" : "Select assignee"
        }
      >
        {people.map((p) => (
          <option key={p.member_id} value={p.member_id}>
            {p.area} · {p.name}
          </option>
        ))}
      </select>
      <Draft key={person.member_id} person={person} project={project} t={t} />
    </>
  );
}
function Draft({ project, person, t }: { project: string; person: DistrictPerson; t: CouncilText }) {
  const uz = t.locale === "uz-UZ",
    ru = t.locale === "ru-RU";
  const action = uz
    ? "Kechikish sababini aniqlab, rejaga yetib olish choralarini taqdim eting."
    : ru
      ? "Выясните причину задержки и предложите меры для выполнения плана."
      : "Investigate the delay and propose a recovery plan.";
  const [task, setTask] = useState<GovTask>();
  const [busy, setBusy] = useState(false);
  const [failed, setFailed] = useState(false);
  if (task)
    return (
      <div>
        ✓ {task.number} · {task.assignee} · {task.due_on}
        <Reminder id={task.id} t={t} />
      </div>
    );
  return (
    <details>
      <summary>{uz ? "Topshiriq shakllantiraymi?" : ru ? "Подготовить поручение?" : "Draft an assignment?"}</summary>
      <form
        className="grid gap-2"
        onSubmit={async (e) => {
          e.preventDefault();
          const form = new FormData(e.currentTarget);
          const title = String(form.get("title")).trim(),
            assignee = String(form.get("assignee")).trim(),
            due_on = String(form.get("due"));
          if (busy || !assignee || title.length < 3 || !window.confirm([title, assignee, due_on].join("\n"))) return;
          setBusy(true);
          setFailed(false);
          try {
            setTask(await api.createGovTask({ title, assignee, due_on }));
          } catch {
            setFailed(true);
          } finally {
            setBusy(false);
          }
        }}
      >
        <textarea
          aria-label={t.brief.tabs[0]}
          className="bg-slate-900 p-2"
          name="title"
          required
          minLength={3}
          maxLength={2000}
          defaultValue={[project, person.area, action].filter(Boolean).join(" · ")}
        />
        <input
          className="bg-slate-900 p-2"
          name="assignee"
          required
          maxLength={160}
          aria-label={uz ? "Mas’ul" : ru ? "Ответственный" : "Assignee"}
          defaultValue={person.name}
        />
        <input
          className="bg-slate-900 p-2"
          aria-label={uz ? "Muddat" : ru ? "Срок" : "Deadline"}
          required
          name="due"
          type="date"
          min={localDate()}
        />
        <button disabled={busy} type="submit">
          {uz ? "Tasdiqlab saqlash" : ru ? "Подтвердить и сохранить" : "Confirm and save"}
        </button>
        {failed && <small role="alert">{t.actions.draftFailed}</small>}
      </form>
    </details>
  );
}
