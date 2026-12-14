"""Dated meeting notices, with no inference from undated minutes or drafts."""

from __future__ import annotations

import re
import uuid
from datetime import date, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ezo_api.db.models import Dispatch


def resolve(text: str, written: date) -> tuple[date, str] | None:
    value = " ".join(text.lower().split())
    match = re.fullmatch(
        r"(bugun|ertaga|indin|бугун|эртага|сегодня|завтра|today|tomorrow|\d{4}-\d{2}-\d{2}|\d{1,2}\.\d{1,2}\.\d{4})"
        r"(?:[, ]+(?:(?:soat|соат|в|at) )?([01]?\d|2[0-3])[:.]([0-5]\d)(?: ?(?:da|да))?)?",
        value,
    )
    if not match:
        return None
    day, hour, minute = match.groups()
    try:
        if "-" in day:
            result = date.fromisoformat(day)
        elif "." in day:
            d, m, y = day.split(".")
            result = date(int(y), int(m), int(d))
        else:
            days = 2 if day == "indin" else int(day in {"ertaga", "эртага", "завтра", "tomorrow"})
            result = written + timedelta(days=days)
    except ValueError:
        return None
    return result, f"{int(hour):02}:{minute}" if hour else ""


async def agenda(
    session: AsyncSession, user_id: uuid.UUID, day: date, timezone: str
) -> list[dict[str, str]]:
    rows = await session.scalars(
        select(Dispatch)
        .where(
            Dispatch.user_id == user_id,
            Dispatch.kind == "meeting",
            Dispatch.status.in_(("sent", "partly_sent")),
            Dispatch.sent_at.is_not(None),
        )
        .order_by(Dispatch.created_at.desc())
        .limit(500)
    )
    result = []
    for row in rows:
        parsed = resolve(row.when_text, row.created_at.astimezone(ZoneInfo(timezone)).date())
        if parsed and parsed[0] == day:
            result.append(
                {"id": str(row.id), "title": row.title, "place": row.place, "time": parsed[1]}
            )
    return sorted(result, key=lambda event: event["time"] or "99")
