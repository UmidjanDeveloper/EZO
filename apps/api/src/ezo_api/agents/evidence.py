"""How much the gathered web evidence is worth, before EZO answers from it.

Pure functions over `SourceRef`s so the research loop stays readable and testable:

- `mark_duplicates`: the same article republished on several sites is one source, not
  several confirmations (word-shingle overlap of the read text).
- `flag_injections`: page text that tries to give an AI instructions is flagged (it stays
  data inside <source> tags; the model is told which source tried).
- `assess`: is the evidence enough to stop searching? Pages actually read count; search
  snippets do not. News needs dated reports inside the freshness window.
- `search_failure_note`: "not configured", "key rejected", "quota used up", "network
  down" and "nothing found" are different answers to the user and stay different.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from urllib.parse import urlsplit

from ezo_api.knowledge.retrieval.sources import SourceRef
from ezo_api.learning.safety import scan_text

SHINGLE = 5
DUPLICATE_OVERLAP = 0.5
NEWS_WINDOW_DAYS = 7
_WORD = re.compile(r"\w+", re.UNICODE)
# Second-level public suffixes seen in Uzbekistan and elsewhere: "kun.uz" is the site,
# "navoiy.gov.uz" belongs to the "navoiy.gov.uz" site, not to "gov.uz".
_SECOND_LEVEL = {"gov.uz", "edu.uz", "org.uz", "com.uz", "co.uk", "gov.ru", "com.ru"}


def site_of(url: str | None) -> str:
    host = (urlsplit(url or "").hostname or "").lower().removeprefix("www.")
    parts = host.split(".")
    if len(parts) >= 3 and ".".join(parts[-2:]) in _SECOND_LEVEL:
        return ".".join(parts[-3:])
    return ".".join(parts[-2:]) if len(parts) >= 2 else host


def _shingles(text: str) -> set[tuple[str, ...]]:
    words = _WORD.findall(text.lower())
    return {tuple(words[i : i + SHINGLE]) for i in range(max(0, len(words) - SHINGLE + 1))}


def mark_duplicates(sources: list[SourceRef]) -> int:
    """Mark later copies of the same text (`extra["duplicate_of"]` = first URL)."""
    kept: list[tuple[SourceRef, set[tuple[str, ...]]]] = []
    marked = 0
    for source in sources:
        if source.kind != "web_page":
            continue
        own = _shingles(source.excerpt)
        if len(own) < 20:
            kept.append((source, own))
            continue
        for earlier, theirs in kept:
            if len(theirs) < 20 or site_of(earlier.url) == site_of(source.url):
                continue
            overlap = len(own & theirs) / min(len(own), len(theirs))
            if overlap >= DUPLICATE_OVERLAP:
                source.extra["duplicate_of"] = earlier.url
                marked += 1
                break
        else:
            kept.append((source, own))
    return marked


def flag_injections(sources: list[SourceRef]) -> list[SourceRef]:
    flagged: list[SourceRef] = []
    for source in sources:
        flags = scan_text(source.excerpt, source.url or source.title, limit=3)
        if flags:
            source.extra["injection_flags"] = sorted({flag.kind for flag in flags})
            flagged.append(source)
    return flagged


def parse_date(value: str | None) -> datetime | None:
    if not value:
        return None
    text = str(value).strip().replace("Z", "+00:00")
    for candidate in (text[:25], text[:19], text[:10]):
        try:
            parsed = datetime.fromisoformat(candidate)
        except ValueError:
            continue
        return parsed if parsed.tzinfo else parsed.replace(tzinfo=UTC)
    return None


@dataclass(slots=True)
class Assessment:
    sufficient: bool
    read_pages: int
    independent_sites: list[str]
    primary_sites: list[str]
    fresh_pages: int
    duplicates: int
    gaps: list[str] = field(default_factory=list)

    def summary(self) -> str:
        return (
            f"{self.read_pages} pages read, {len(self.independent_sites)} independent sites"
            f" ({len(self.primary_sites)} official/primary), {self.fresh_pages} dated recently,"
            f" {self.duplicates} duplicate copies"
        )


def _relevant(source: SourceRef, terms: set[str]) -> bool:
    if not terms:
        return True
    words = set(_WORD.findall(source.excerpt.lower()[:20_000]))
    return any(any(word.startswith(term) for word in words) for term in terms)


def place_terms(names: tuple[str, ...] | list[str]) -> set[str]:
    """Word starts of a place's names ("xatir", "хатыр", "khaty")."""
    return {words[0][:5] for name in names if (words := _WORD.findall(name.lower()))}


def key_terms(*texts: str) -> set[str]:
    """Word starts that a relevant page should contain (place names, the topic noun)."""
    stop = {
        "haqida", "malumot", "ma'lumot", "bering", "menga", "nechta", "qancha", "qanday",
        "nima", "bugungi", "about", "tell", "what", "which", "сколько", "расскажи", "какой",
    }  # fmt: skip
    terms: set[str] = set()
    for text in texts:
        for word in _WORD.findall(text.lower()):
            if len(word) >= 5 and word not in stop:
                terms.add(word[:5])
    return terms


def assess(
    sources: list[SourceRef],
    *,
    freshness: str | None,
    terms: set[str],
    required: set[str] | None = None,
    now: datetime | None = None,
    news_window_days: int = NEWS_WINDOW_DAYS,
) -> Assessment:
    """`terms`: a relevant page mentions one of them; `required` (e.g. the place's name in
    any spelling): it must also mention one of these."""
    now = now or datetime.now(UTC)
    read = [
        s
        for s in sources
        if s.kind == "web_page" and s.excerpt.strip() and "duplicate_of" not in s.extra
    ]
    relevant = [s for s in read if _relevant(s, terms) and (not required or _relevant(s, required))]
    sites = sorted({site_of(s.url) for s in relevant if s.url})
    primary = sorted({site_of(s.url) for s in relevant if s.url and s.primary})
    window = now - timedelta(days=news_window_days)
    fresh = [s for s in relevant if (d := parse_date(s.date)) is not None and d >= window]
    duplicates = sum(1 for s in sources if "duplicate_of" in s.extra)

    gaps: list[str] = []
    if not read:
        gaps.append("no page could be opened and read (only search snippets, if any)")
    elif not relevant:
        gaps.append("the pages read do not mention the subject of the question")
    if freshness == "news":
        sufficient = len(fresh) >= 1 and len(sites) >= 1
        if not fresh:
            gaps.append(f"no dated report from the last {news_window_days} days was found")
    else:
        sufficient = bool(primary) or len(sites) >= 2
        if relevant and not sufficient:
            gaps.append("only one independent site, and it is not an official source")
        if freshness == "volatile" and relevant and not any(s.date for s in relevant):
            gaps.append("the pages read carry no date; figures may be outdated")
    return Assessment(sufficient, len(read), sites, primary, len(fresh), duplicates, gaps)


_FAILURE_TEXT = {
    "not_configured": (
        "Web search is not configured in this EZO installation, so nothing was searched "
        "online. The owner can add TAVILY_API_KEY, an Anthropic key with web search, or use "
        "the Gemini key (EZO_WEB_SEARCH_PROVIDER=gemini)."
    ),
    "auth": "The web search provider rejected EZO's key, so nothing was searched online.",
    "quota": "The web search quota is used up for now, so nothing (more) was searched online.",
    "network": "The web search provider could not be reached (network problem).",
    "timeout": "The web search provider did not answer in time.",
    "invalid_response": "The web search provider sent an answer EZO could not read.",
    "blocked": "The web search provider refused this query.",
    "unsupported_query": "The web search provider did not accept this query.",
    "provider": "The web search provider returned an error.",
}


def search_failure_note(kinds: list[str], *, any_results: bool) -> str | None:
    """One honest sentence about why web evidence is missing (None when it is not)."""
    if any_results:
        return None
    for kind in (
        "not_configured",
        "auth",
        "quota",
        "network",
        "timeout",
        "invalid_response",
        "blocked",
        "unsupported_query",
        "provider",
    ):
        if kind in kinds:
            return (
                _FAILURE_TEXT[kind]
                + " Tell the user exactly this (it is not the same as 'nothing exists online')"
                " and do not present unverified information as current."
            )
    return (
        "The web search worked but found no usable pages for this question. Say that "
        "nothing reliable was found; do not fill the gap from memory as if it were verified."
    )
