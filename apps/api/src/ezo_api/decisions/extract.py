"""Reading an act or meeting minutes for the assignments a district/city hokimiyat must act on.

One model call returns JSON. Nothing is invented: an assignment needs the text's own words,
a deadline only when the text states one, and "for_us" only when the text addresses local
hokimiyats (or the owner's region/district) — otherwise it stays false.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from typing import Any

from ezo_api.agents.llm import complete, extract_json
from ezo_api.providers.types import ChatMessage, ImageInput

MAX_CHARS = 60_000

SYSTEM = (
    "You read Uzbek official acts (decrees, resolutions, laws) and meeting minutes for a "
    "district or city hokimiyat in Uzbekistan. Return ONLY one JSON object:\n"
    '{"summary": "3-5 sentences in Uzbek (Latin): what the document decides",\n'
    ' "assignments": [{"title": "the task in the text\'s own words, Uzbek Latin, <= 400 chars",\n'
    '   "responsible": "who must do it, as the text names them (\'\' if not named)",\n'
    '   "due_on": "YYYY-MM-DD only if the text states a date, else null",\n'
    '   "deadline_text": "the deadline as written (e.g. \'2027-yil 1-martgacha\', '
    "'har chorakda'), else ''\",\n"
    '   "for_us": true only if the text assigns it to local hokimiyats / hokims / district '
    "or city bodies, or names the owner's region or district}]}\n"
    "Rules: list at most 40 assignments, most relevant to a local hokimiyat first. Never invent "
    "tasks, names, numbers or dates that are not in the text. If the document has no "
    'assignments, return "assignments": [].'
)


class ExtractError(RuntimeError):
    def __init__(self, message: str, code: str = "failed") -> None:
        super().__init__(message)
        self.message = message
        self.code = code


@dataclass(slots=True)
class Extraction:
    summary: str
    assignments: list[dict[str, Any]] = field(default_factory=list)
    truncated: bool = False
    provider: str | None = None


def _date(value: Any) -> str | None:
    if not isinstance(value, str):
        return None
    try:
        return date.fromisoformat(value.strip()[:10]).isoformat()
    except ValueError:
        return None


def clean(raw: dict[str, Any] | None) -> tuple[str, list[dict[str, Any]]]:
    if not isinstance(raw, dict):
        raise ExtractError("The AI reply could not be read as JSON.", "bad_reply")
    summary = str(raw.get("summary") or "").strip()[:3000]
    out: list[dict[str, Any]] = []
    for item in raw.get("assignments") or []:
        if not isinstance(item, dict):
            continue
        title = " ".join(str(item.get("title") or "").split())[:400]
        if len(title) < 5:
            continue
        out.append(
            {
                "title": title,
                "responsible": " ".join(str(item.get("responsible") or "").split())[:200],
                "due_on": _date(item.get("due_on")),
                "deadline_text": " ".join(str(item.get("deadline_text") or "").split())[:120],
                "for_us": item.get("for_us") is True,
                "task_id": None,
            }
        )
        if len(out) >= 40:
            break
    return summary, out


async def extract(
    router: Any,
    *,
    title: str,
    text: str = "",
    images: list[bytes] | None = None,
    pages: int = 0,
    region: str = "",
    keywords: str = "",
) -> Extraction:
    """Assignments from the document's text or, for a scan, from its page images."""
    if router.is_offline:
        raise ExtractError("Reading assignments needs a connected AI provider.", "offline")
    body = text.strip()
    scans = images or []
    if len(body) < 40 and not scans:
        raise ExtractError("The document has no readable text.", "empty")
    header = (
        f"Owner's region/district: {region or 'not set'}\n"
        f"Owner's topics: {keywords or 'not set'}\n\n"
    )
    if scans:
        truncated = pages > len(scans)
        context = header + (
            f'The attached images are pages 1-{len(scans)} of the scanned document "{title[:300]}"'
            + (f" ({pages} pages in total)." if pages else ".")
            + " Read them in order."
        )
        message = ChatMessage("user", context, tuple(ImageInput("image/jpeg", i) for i in scans))
        route = "vision"
    else:
        truncated = len(body) > MAX_CHARS
        context = header + f'<document title="{title[:300]}">\n{body[:MAX_CHARS]}\n</document>'
        message = ChatMessage("user", context)
        route = "chat"
    completion = await complete(
        router, route, system=SYSTEM, messages=[message], max_output_tokens=6_000
    )
    summary, assignments = clean(extract_json(completion.text))
    return Extraction(
        summary=summary,
        assignments=assignments,
        truncated=truncated or completion.truncated,
        provider=completion.provider,
    )
