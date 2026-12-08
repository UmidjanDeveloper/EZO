"""LEX.UZ's public "new in legislation" RSS feed (https://lex.uz/uz/rss, Latin script).

Each item looks like::

    <title>… chora-tadbirlari toʻgʻrisida</title>
    <link>/uz/docs/-8651843</link>
    <description>Oʻzbekiston Respublikasi Prezidentining qarori №PQ-412. Qabul qilingan sana
    03.12.2026. Kuchga kirish sanasi 04.12.2026</description>

Parsed with the standard library (no entities or DTDs are resolved: defusedxml-safe input
is not assumed, so `_safe` rejects any DOCTYPE before parsing).
"""

from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from datetime import date

FEED_URL = "https://lex.uz/uz/rss"
_ID = re.compile(r"/docs/-?(\d{1,12})")
_NUMBER = re.compile(r"№\s*([^\s.]+(?:\.[^\s.]+)*)")
_DATE = re.compile(r"Qabul qilingan sana\s+(\d{2})\.(\d{2})\.(\d{4})")
_TYPE = re.compile(
    r"\b(Farmoni|farmoni|farmoyishi|qarori|Qonuni|qonuni|buyrugʻi|buyrug'i|"
    r"qoʻshma qarori|Qaror)\b"
)
_TYPES = {
    "farmoni": "Farmon",
    "farmoyishi": "Farmoyish",
    "qarori": "Qaror",
    "qaror": "Qaror",
    "qonuni": "Qonun",
    "buyrugʻi": "Buyruq",
    "buyrug'i": "Buyruq",
    "qoʻshma qarori": "Qoʻshma qaror",
}


class FeedError(ValueError):
    pass


@dataclass(frozen=True, slots=True)
class FeedItem:
    source_id: str
    title: str
    url: str
    issuer: str
    doc_type: str
    number: str
    adopted_on: date | None


def _safe(data: bytes) -> bytes:
    head = data[:4096].lower()
    if b"<!doctype" in head or b"<!entity" in data.lower():
        raise FeedError("The feed declares a DOCTYPE or entities; Optimus does not parse it.")
    return data


def describe(description: str) -> tuple[str, str, str, date | None]:
    """(issuer, type, number, adopted_on) from an item's description."""
    text = " ".join(description.split())
    head = text.split("№", 1)[0].split(" рег.", 1)[0].strip(" .")
    found = _TYPE.search(head)
    doc_type = _TYPES.get(found.group(1).lower(), "") if found else ""
    issuer = head[: found.start()].strip() if found else head
    number_match = _NUMBER.search(text)
    number = number_match.group(1).rstrip(".") if number_match else ""
    adopted: date | None = None
    if day := _DATE.search(text):
        try:
            adopted = date(int(day.group(3)), int(day.group(2)), int(day.group(1)))
        except ValueError:
            adopted = None
    return issuer[:600], doc_type, number[:80], adopted


def parse_feed(data: bytes) -> list[FeedItem]:
    try:
        root = ET.fromstring(_safe(data))  # noqa: S314 - DOCTYPE/entities refused above
    except ET.ParseError as exc:
        raise FeedError(f"The LEX.UZ feed is not valid XML ({exc}).") from exc
    items: list[FeedItem] = []
    seen: set[str] = set()
    for item in root.iter("item"):
        link = (item.findtext("link") or item.findtext("guid") or "").strip()
        match = _ID.search(link)
        title = " ".join((item.findtext("title") or "").split())
        if not match or not title:
            continue
        doc_id = match.group(1)
        if doc_id in seen:
            continue
        seen.add(doc_id)
        issuer, doc_type, number, adopted = describe(item.findtext("description") or "")
        items.append(
            FeedItem(
                source_id=doc_id,
                title=title[:2000],
                url=f"https://lex.uz/docs/{doc_id}",
                issuer=issuer,
                doc_type=doc_type,
                number=number,
                adopted_on=adopted,
            )
        )
    return items
