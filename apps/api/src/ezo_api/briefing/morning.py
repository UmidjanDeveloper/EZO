# ruff: noqa: E501  (spoken Uzbek/Russian sentences kept on one line)
"""The proactive morning briefing: what the hokim needs to know today, read from the
database only and spoken in a few sentences.

Each sentence appears only when its data exists, and every number is a count of real rows
(today's meetings, yesterday's unfinished tasks, mahallas whose unemployment rose since the
previous dated report, a new act's clauses for the district and the task drafts made from
them). Nothing is estimated; a source that could not be read is left out, never filled in.
Hamroh only offers: drafts become tasks after the owner confirms them.
"""

from __future__ import annotations

import re
import uuid
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from typing import Any, Literal
from zoneinfo import ZoneInfo

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from ezo_api.chancery.agenda import agenda
from ezo_api.db.models import Appeal, Decision, DistrictProject, GovTask, Meeting
from ezo_api.district import platform

Lang = Literal["uz", "ru", "en"]
MAX_AREAS = 5

_UNITS_UZ = [
    "nol",
    "bitta",
    "ikkita",
    "uchta",
    "to‘rtta",
    "beshta",
    "oltita",
    "yettita",
    "sakkizta",
    "to‘qqizta",
]
_TENS_UZ = [
    "",
    "o‘n",
    "yigirma",
    "o‘ttiz",
    "qirq",
    "ellik",
    "oltmish",
    "yetmish",
    "sakson",
    "to‘qson",
]
_UNITS_BARE = ["", "bir", "ikki", "uch", "to‘rt", "besh", "olti", "yetti", "sakkiz", "to‘qqiz"]


def uz_count(n: int) -> str:
    """ "uchta", "o‘n ikkita", "yigirma beshta" — how a number is said before a noun; digits
    from 100 up (a screen reader reads them well)."""
    if n < 0 or n >= 100:
        return f"{n} ta"
    if n < 10:
        return _UNITS_UZ[n]
    tens, units = divmod(n, 10)
    return _TENS_UZ[tens] + (" " + _UNITS_UZ[units] if units else "ta")


@dataclass(slots=True)
class Item:
    kind: str
    count: int
    text: str
    link: str = ""
    details: list[str] = field(default_factory=list)

    def as_dict(self) -> dict[str, Any]:
        return {
            "kind": self.kind,
            "count": self.count,
            "text": self.text,
            "link": self.link,
            "details": self.details,
        }


def _greeting(lang: Lang, name: str | None, hour: int) -> str:
    who = f", {name}" if name else ""
    if lang == "ru":
        return ("Доброе утро" if hour < 12 else "Здравствуйте") + who + "."
    if lang == "en":
        return ("Good morning" if hour < 12 else "Hello") + who + "."
    return f"Assalomu alaykum{who}."


def _say(lang: Lang, uz: str, ru: str, en: str) -> str:
    return ru if lang == "ru" else en if lang == "en" else uz


def _rate_column(table: dict[str, Any]) -> int | None:
    for index, column in enumerate(table.get("columns") or []):
        if index and platform.reports_unemployment({"tables": [{"columns": [column]}]}):
            return index
    return None


def _rates(tables: list[Any]) -> dict[str, float]:
    for table in tables or []:
        if not isinstance(table, dict):
            continue
        column = _rate_column(table)
        if column is None:
            continue
        out: dict[str, float] = {}
        for row in table.get("rows") or []:
            if (
                isinstance(row, list)
                and len(row) > column
                and isinstance(row[column], int | float)
                and not isinstance(row[column], bool)
            ):
                out[str(row[0])] = float(row[column])
        return out
    return {}


def rising_unemployment(
    snapshot: dict[str, Any] | None,
) -> tuple[list[tuple[str, float, float]], str, str]:
    """Mahallas whose unemployment rate rose since the previous dated report (largest rise
    first), with both report dates; empty without two comparable reports."""
    snapshot = snapshot or {}
    previous = snapshot.get("previous") or {}
    now = _rates(snapshot.get("tables") or [])
    before = _rates(previous.get("tables") or [])
    rises = [
        (area, before[area], value)
        for area, value in now.items()
        if area in before and value > before[area]
    ]
    rises.sort(key=lambda r: (-(r[2] - r[1]), r[0]))
    return rises, str(previous.get("observed_on") or ""), str(snapshot.get("observed_on") or "")


def _pct(value: float) -> str:
    return f"{value:.1f}".rstrip("0").rstrip(".").replace(".", ",") + "%"


async def compose(
    db: AsyncSession,
    user_id: uuid.UUID,
    *,
    timezone: str,
    name: str | None = None,
    lang: Lang = "uz",
    now: datetime | None = None,
) -> dict[str, Any]:
    zone = ZoneInfo(timezone)
    moment = (now or datetime.now(zone)).astimezone(zone)
    day: date = moment.date()
    yesterday = day - timedelta(days=1)
    items: list[Item] = []

    # Today's meetings: invitations sent for today, and meetings recorded for today.
    events = await agenda(db, user_id, day, timezone)
    titles = {e["title"].strip().lower() for e in events}
    held = (
        await db.scalars(select(Meeting).where(Meeting.user_id == user_id, Meeting.held_on == day))
    ).all()
    lines = [
        f"{e['time'] or '—'} · {e['title']}" + (f" · {e['place']}" if e.get("place") else "")
        for e in events
    ]
    lines += [m.title for m in held if m.title.strip().lower() not in titles]
    if lines:
        n = len(lines)
        items.append(
            Item(
                "meetings",
                n,
                _say(
                    lang,
                    f"Bugun {uz_count(n)} yig‘ilishingiz bor.",
                    f"Сегодня у вас совещаний: {n}.",
                    f"You have {n} meeting{'s' if n != 1 else ''} today.",
                ),
                "/chancery",
                lines[:6],
            )
        )

    # Tasks: yesterday's that are still open, and everything overdue.
    late_yesterday, overdue, due_today = (
        await db.execute(
            select(
                func.count().filter(GovTask.status == "open", GovTask.due_on == yesterday),
                func.count().filter(GovTask.status == "open", GovTask.due_on < day),
                func.count().filter(GovTask.status == "open", GovTask.due_on == day),
            ).where(GovTask.user_id == user_id)
        )
    ).one()
    if late_yesterday:
        rows = (
            await db.scalars(
                select(GovTask)
                .where(
                    GovTask.user_id == user_id,
                    GovTask.status == "open",
                    GovTask.due_on == yesterday,
                )
                .order_by(GovTask.number)
                .limit(6)
            )
        ).all()
        items.append(
            Item(
                "tasks_yesterday",
                late_yesterday,
                _say(
                    lang,
                    f"Kecha muddati tugagan topshiriqlardan {uz_count(late_yesterday)} bajarilmagan.",
                    f"Из поручений со сроком на вчера не выполнено: {late_yesterday}.",
                    f"{late_yesterday} task{'s' if late_yesterday != 1 else ''} due yesterday {'are' if late_yesterday != 1 else 'is'} not done.",
                ),
                "/chancery",
                [
                    f"{t.number} · {t.title[:120]}"
                    + (f" — {t.assignee_name}" if t.assignee_name else "")
                    for t in rows
                ],
            )
        )
    if overdue > late_yesterday:
        items.append(
            Item(
                "tasks_overdue",
                overdue,
                _say(
                    lang,
                    f"Jami muddati o‘tgan topshiriqlar: {overdue}.",
                    f"Всего просроченных поручений: {overdue}.",
                    f"Overdue tasks in all: {overdue}.",
                ),
                "/chancery",
            )
        )
    if due_today:
        items.append(
            Item(
                "tasks_today",
                due_today,
                _say(
                    lang,
                    f"Bugun muddati tugaydigan topshiriqlar: {due_today}.",
                    f"Поручений со сроком сегодня: {due_today}.",
                    f"Tasks due today: {due_today}.",
                ),
                "/chancery",
            )
        )
    appeals = await db.scalar(
        select(func.count())
        .select_from(Appeal)
        .where(
            Appeal.user_id == user_id,
            Appeal.status.not_in(("answered", "closed")),
            Appeal.due_on < day,
        )
    )
    if appeals:
        items.append(
            Item(
                "appeals_overdue",
                int(appeals),
                _say(
                    lang,
                    f"Muddati o‘tgan murojaatlar: {appeals}.",
                    f"Просроченных обращений: {appeals}.",
                    f"Overdue citizens' appeals: {appeals}.",
                ),
                "/chancery",
            )
        )

    # Employment: mahallas whose unemployment rose since the previous dated report.
    for project in (
        await db.scalars(
            select(DistrictProject).where(
                DistrictProject.user_id == user_id, DistrictProject.status == "active"
            )
        )
    ).all():
        rises, since, until = rising_unemployment(project.snapshot)
        if not rises:
            continue
        n = len(rises)
        items.append(
            Item(
                "employment",
                n,
                _say(
                    lang,
                    f"{uz_count(n).capitalize()} mahallada bandlik ko‘rsatkichi pasaygan (ishsizlik oshgan).",
                    f"В махаллях ({n}) показатель занятости снизился — безработица выросла.",
                    f"Employment fell in {n} mahalla{'s' if n != 1 else ''} (unemployment rose).",
                ),
                f"/district?project={project.id}",
                [f"{area}: {_pct(old)} → {_pct(new)}" for area, old, new in rises[:MAX_AREAS]]
                + ([f"{project.name} · {since} → {until}"] if since and until else []),
            )
        )
        break  # one comparable report is enough for the spoken brief

    # New acts: clauses for the district and task drafts waiting for confirmation.
    decisions = (
        await db.scalars(
            select(Decision)
            .where(Decision.user_id == user_id, Decision.status == "analysed")
            .order_by(Decision.analysed_at.desc().nulls_last(), Decision.created_at.desc())
            .limit(20)
        )
    ).all()
    pending = [
        (d, [a for a in d.assignments if a.get("for_us") and not a.get("task_id")])
        for d in decisions
    ]
    pending = [(d, ours) for d, ours in pending if ours]
    offer: dict[str, Any] | None = None
    if pending:
        decision, ours = pending[0]
        label = (
            " ".join(p for p in (decision.doc_type, decision.number) if p) or decision.title[:80]
        )
        who = f"{decision.issuer} {decision.doc_type} {decision.number}".lower()
        president = any(w in who for w in ("prezident", "president", "президент")) or bool(
            re.match(r"(pf|pq|пф|пқ|уп|пп)[-–]", (decision.number or "").lower())
        )
        n = len(ours)
        whose = _say(
            lang,
            "Prezidentning yangi qarorida" if president else f"«{label}» hujjatida",
            "В новом документе президента" if president else f"В документе «{label}»",
            "The President's new act" if president else f"The act «{label}»",
        )
        items.append(
            Item(
                "decision",
                n,
                _say(
                    lang,
                    f"{whose} tumanimizga tegishli {uz_count(n)} band aniqlandi. Ular bo‘yicha topshiriq loyihalarini tayyorladim.",
                    f"{whose} найдено пунктов, касающихся района: {n}. По ним подготовлены проекты поручений.",
                    f"{whose} has {n} clause{'s' if n != 1 else ''} for our district; I prepared task drafts for them.",
                ),
                f"/decisions?open={decision.id}",
                [a["title"][:140] for a in ours[:5]],
            )
        )
        offer = {
            "question": _say(
                lang, "Ko‘rsatishimni xohlaysizmi?", "Показать их?", "Shall I show them?"
            ),
            "link": f"/decisions?open={decision.id}",
            "decision_id": str(decision.id),
            "drafts": n,
        }

    greeting = _greeting(lang, name, moment.hour)
    if not items:
        quiet = _say(
            lang,
            "Bugun shoshilinch masala yo‘q: muddati o‘tgan topshiriq ham, yangi qaror ham topilmadi.",
            "Сегодня срочных вопросов нет: ни просроченных поручений, ни новых документов.",
            "Nothing urgent today: no overdue tasks and no new acts.",
        )
        speech = f"{greeting} {quiet}"
    else:
        speech = " ".join(
            [greeting, *(i.text for i in items), *([offer["question"]] if offer else [])]
        )
    return {
        "day": day.isoformat(),
        "generated_at": moment.isoformat(timespec="minutes"),
        "greeting": greeting,
        "items": [i.as_dict() for i in items],
        "offer": offer,
        "speech": speech,
    }
