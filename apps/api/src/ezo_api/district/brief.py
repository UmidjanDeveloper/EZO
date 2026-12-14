# ruff: noqa: E501  (user-facing Uzbek text kept on one line)
"""The hokim's morning brief: every active hokimiyat project in a few lines, what changed
since the last brief, which connection failed, and what is overdue in the chancery.

Plain text for Telegram. The numbers are the platforms' own; nothing is guessed.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import date
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from ezo_api.district import service as district
from ezo_api.district.platform import fmt

INDICATORS = 5  # per platform project: its first ones, the platform orders them by weight


@dataclass(slots=True)
class Brief:
    text: str
    values: dict[str, dict[str, float]] = field(default_factory=dict)  # for tomorrow's change


def _unit(unit: str) -> str:
    return "%" if unit == "foiz" else f" {unit}" if unit else ""


def _change(now: float, before: float | None) -> str:
    if before is None or now == before:
        return ""
    sign = "+" if now > before else "−"
    return f" ({sign}{fmt(abs(now - before))})"


async def compose(
    db: AsyncSession,
    services: Any,
    space: uuid.UUID,
    *,
    previous: dict[str, dict[str, float]] | None = None,
    on: date | None = None,
) -> Brief:
    """Read every active project once more (forced), then write the brief."""
    from ezo_api.chancery import service as office

    settings = services.settings
    on = on or district.today(settings)
    previous = previous or {}
    values: dict[str, dict[str, float]] = {}
    from ezo_api.chancery.agenda import agenda

    blocks: list[str] = []
    notices = await agenda(db, space, on, settings.timezone)
    if notices:
        blocks.append(f"Bugungi yuborilgan taklifnomalar bo‘yicha yig‘ilishlar · {len(notices)}")
        blocks.extend(f"• {n['time']} {n['title']}" for n in notices[:5])
    failed: list[str] = []
    for row in await district.projects(db, space):
        if row.status != "active":
            continue
        if row.source_kind == "api":
            try:
                await district.sync(db, row, settings, services.fetcher, force=True)
            except district.DistrictError as exc:
                row.last_sync_error = exc.message
        if row.last_sync_error:
            failed.append(f"• {row.name}: {row.last_sync_error[:160]}")
        lines = [f"▪ {row.name}"]
        before = previous.get(str(row.id), {})
        snapshot = row.snapshot or {}
        if snapshot or (row.source or {}).get("format") == "platform":
            kept: dict[str, float] = {}
            for item in (snapshot.get("indicators") or [])[:INDICATORS]:
                value = float(item.get("value") or 0)
                key = str(item.get("key") or item.get("name"))
                kept[key] = value
                lines.append(
                    f"   {item.get('name')}: {fmt(value)}{_unit(str(item.get('unit') or ''))}{_change(value, before.get(key))}"
                )
            if not kept:
                lines.append("   Platformadan hali ma'lumot o'qilmagan.")
            values[str(row.id)] = kept
        else:
            status = await district.status(db, row, settings)
            pct = f"{fmt(status.percent)}%" if status.percent is not None else "—"
            lines.append(
                f"   Bajarildi: {fmt(status.done)} / {fmt(status.target)} {row.unit} ({pct}){_change(status.done, before.get('done'))}; orqada {len(status.behind)} kishi"
            )
            values[str(row.id)] = {"done": float(status.done)}
        blocks.append("\n".join(lines))

    overdue_appeals = sum(
        office.appeal_state(a, on) == "overdue" for a in await office.open_appeals(db, space)
    )
    overdue_tasks = sum(
        office.task_state(t, on) == "overdue" for t in await office.open_tasks(db, space)
    )

    parts = [f"Assalomu alaykum! {on:%d.%m.%Y} holatiga qisqa xulosa."]
    parts.append("\n\n".join(blocks) if blocks else "Faol loyiha yo'q.")
    if failed:
        parts.append("Ulanishda muammo:\n" + "\n".join(failed))
    if overdue_appeals or overdue_tasks:
        parts.append(
            f"Devonxona: muddati o'tgan {overdue_appeals} ta murojaat, {overdue_tasks} ta topshiriq."
        )
    parts.append("Batafsil yoki Word hisobot uchun Hamrohga yozing.")
    return Brief("\n\n".join(parts), values)
