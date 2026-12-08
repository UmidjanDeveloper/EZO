"""How much the gathered web evidence is worth, before Optimus answers from it.

Pure functions over `SourceRef`s so the research loop stays readable and testable:

- `mark_duplicates`: the same article republished on several sites is one source, not
  several confirmations (word-shingle overlap of the read text).
- `flag_injections`: page text that tries to give an AI instructions is flagged (it stays
  data inside <source> tags; the model is told which source tried).
- `assess`: is the evidence enough to stop searching? Pages actually read count; search
  snippets do not. News needs dated reports inside the freshness window.
- `cover`: claim level. A page "supports" a sub-question only when one passage (a few
  sentences) names the subject (and the place, if the question has one) AND holds an
  answer of the expected kind (a number, a date, a person's name). A keyword anywhere on
  the page is not enough. Passages about the country or the region as a whole are not a
  district's figure.
- `kind_of`: read page, search snippet, duplicate copy or user-generated opinion.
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


AnswerKind = str  # "number" | "date" | "person" | "any"

_ASKS_NUMBER = re.compile(
    r"\b(nech(a|ta)|qancha|aholi|maydon|soni|narx|kurs|foiz|how (many|much)|population|area|"
    r"price|rate|number of|сколько|населени|площад|цен[аы]|курс|нечта|қанча|аҳоли)",
    re.IGNORECASE,
)
_ASKS_DATE = re.compile(
    r"\b(qachon|qaysi (sana|yil|kun)|sanada|yili|when|what year|date|когда|в каком году|"
    r"дата|қачон)",
    re.IGNORECASE,
)
_ASKS_PERSON = re.compile(r"\b(kim|who|кто|ким)\b", re.IGNORECASE)
_NUMBER = re.compile(r"\d")
_DATE = re.compile(
    r"(\b(1[5-9]|20)\d{2}\b|\b\d{1,2}[./-]\d{1,2}[./-]\d{2,4}\b|"
    r"\b(yanvar|fevral|mart|aprel|may|iyun|iyul|avgust|sentabr|oktabr|noyabr|dekabr|"
    r"january|february|march|april|june|july|august|september|october|november|december|"
    r"январ|феврал|март|апрел|ма[йя]|июн|июл|август|сентябр|октябр|ноябр|декабр)\w*)",
    re.IGNORECASE,
)
# Two capitalised words in a row ("Shavkat Mirziyoyev", "Эммануэль Макрон").
_PERSON = re.compile(r"\b[A-ZА-ЯЁЎҚҒҲ][\w'ʻ’-]+\s+[A-ZА-ЯЁЎҚҒҲ][\w'ʻ’-]+")
_SENTENCE = re.compile(r"(?<=[.!?\n])\s+")
# The whole country or region: not a district's figure.
_WIDER_AREA = re.compile(
    r"\b(o'zbekiston|respublika|uzbekistan|республик|узбекистан|ўзбекистон|mamlakat|"
    r"country|страна|viloyat\w*|region|област\w*)",
    re.IGNORECASE,
)
_SPLIT_CLAUSES = re.compile(r"\?|;|\b(va|hamda|and|и|ва)\b(?=\s+\w+\s+\w+)", re.IGNORECASE)
_OPINION = re.compile(
    r"\b(menimcha|nazarimda|i think|in my opinion|imho|я думаю|по-моему|мне кажется)\b",
    re.IGNORECASE,
)


def answer_kind(question: str) -> AnswerKind:
    """What a supporting passage must contain besides the subject."""
    if _ASKS_DATE.search(question):
        return "date"
    if _ASKS_PERSON.search(question):
        return "person"
    if _ASKS_NUMBER.search(question):
        return "number"
    return "any"


def sub_questions(question: str) -> list[str]:
    """The parts of a question that each need their own evidence ("Xatirchi aholisi va
    maydoni qancha?" → two parts). One part when it cannot be split sensibly."""
    parts = [p.strip(" ,.") for p in _SPLIT_CLAUSES.split(question) if p and p.strip(" ,.")]
    parts = [p for p in parts if p.lower() not in {"va", "hamda", "and", "и", "ва"}]
    useful = [p for p in parts if len(_WORD.findall(p)) >= 2]
    if len(useful) <= 1:
        return [question.strip()]
    # "aholisi va maydoni qancha?": the asking word belongs to every part.
    kind = answer_kind(question)
    return [p if answer_kind(p) != "any" or kind == "any" else f"{p} ({kind})" for p in useful][:4]


def _has(text: str, kind: AnswerKind) -> bool:
    if kind == "number":
        return bool(_NUMBER.search(text))
    if kind == "date":
        return bool(_DATE.search(text))
    if kind == "person":
        return bool(_PERSON.search(text))
    return True


def _mentions(lowered: str, terms: set[str]) -> bool:
    words = _WORD.findall(lowered)
    return any(any(word.startswith(term) for word in words) for term in terms)


_LOCAL_WORD = re.compile(r"\b(tuman\w*|district|район\w*|туман\w*)", re.IGNORECASE)


def supporting_passage(
    text: str, terms: set[str], kind: AnswerKind, place: set[str] | None = None
) -> tuple[str | None, bool]:
    """(the passage that answers, whether a wider-area figure was seen instead).

    The subject and the answer must sit in one sentence. With a place: best is a sentence
    naming the place and no wider area; then one that refers to the district ("tuman
    aholisi ...") right after the place was named; a sentence about the whole country or
    region that does not name the place is a wider-area figure, never the place's own."""
    sentences = [s.strip() for s in _SENTENCE.split(text[:20_000]) if s.strip()]
    wider = False
    best: tuple[int, str] | None = None
    for index, sentence in enumerate(sentences):
        lowered = sentence.lower()
        if terms and not _mentions(lowered, terms):
            continue
        if not _has(sentence, kind):
            continue
        window = " ".join(sentences[max(0, index - 1) : index + 2])
        if not place:
            return window[:400], wider
        named = _mentions(lowered, place)
        broad = bool(_WIDER_AREA.search(lowered))
        recent = " ".join(sentences[max(0, index - 3) : index]).lower()
        if named and not broad:
            return window[:400], wider
        if named:
            score = 1  # names the place and a wider area: maybe the region's figure
        elif _LOCAL_WORD.search(lowered) and not broad and _mentions(recent, place):
            score = 2  # "tuman aholisi ..." just after the place was named
        else:
            wider = wider or broad
            continue
        if best is None or score > best[0]:
            best = (score, window[:400])
    return (best[1] if best else None), wider


@dataclass(slots=True)
class Coverage:
    question: str
    kind: AnswerKind
    supported_by: list[str] = field(default_factory=list)
    """URLs of read pages with a passage that answers this part."""
    wider_area_only: bool = False

    @property
    def covered(self) -> bool:
        return bool(self.supported_by)


def cover(sources: list[SourceRef], question: str, place: set[str] | None = None) -> list[Coverage]:
    """Which read pages answer which part of the question (sets `extra["supports"]`)."""
    parts = sub_questions(question)
    result: list[Coverage] = []
    for index, part in enumerate(parts):
        kind = answer_kind(part) if answer_kind(part) != "any" else answer_kind(question)
        own = key_terms(part) - (place or set())
        item = Coverage(part, kind)
        for source in sources:
            if source.kind != "web_page" or "duplicate_of" in source.extra:
                continue
            passage, wider = supporting_passage(source.excerpt, own, kind, place)
            item.wider_area_only = item.wider_area_only or wider
            if passage is not None and source.url:
                item.supported_by.append(source.url)
                supports = source.extra.setdefault("supports", [])
                if index not in supports:
                    supports.append(index)
                source.extra.setdefault("support_passage", passage)
                if (refers := _DATE.search(passage)) is not None:
                    source.extra.setdefault("refers_to", refers.group(0))
        if item.supported_by:
            item.wider_area_only = False
        result.append(item)
    return result


def kind_of(source: SourceRef) -> str:
    """read | snippet | duplicate | opinion (user-generated or a stated opinion)."""
    if "duplicate_of" in source.extra:
        return "duplicate"
    if source.kind != "web_page" or source.extra.get("snippet_only"):
        return "snippet"
    if source.source_name == "social" or source.reliability <= 0.35:
        return "opinion"
    if _OPINION.search(source.excerpt[:3000]):
        return "opinion"
    return "read"


@dataclass(slots=True)
class Assessment:
    sufficient: bool
    read_pages: int
    independent_sites: list[str]
    primary_sites: list[str]
    fresh_pages: int
    duplicates: int
    gaps: list[str] = field(default_factory=list)
    coverage: list[Coverage] = field(default_factory=list)

    @property
    def not_found(self) -> list[str]:
        """The parts of the question no read page answers."""
        return [c.question for c in self.coverage if not c.covered]

    def summary(self) -> str:
        text = (
            f"{self.read_pages} pages read, {len(self.independent_sites)} independent sites"
            f" ({len(self.primary_sites)} official/primary), {self.fresh_pages} dated recently,"
            f" {self.duplicates} duplicate copies"
        )
        if self.coverage:
            covered = sum(1 for c in self.coverage if c.covered)
            text += f", {covered}/{len(self.coverage)} parts of the question answered"
        return text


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
    question: str | None = None,
) -> Assessment:
    """`terms`: a relevant page mentions one of them; `required` (e.g. the place's name in
    any spelling): it must also mention one of these. With `question`, every part of it
    must be answered by a passage of a read page (claim level), not just mentioned."""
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
    coverage: list[Coverage] = []
    if question and relevant:
        usable = [s for s in relevant if kind_of(s) != "opinion"]
        coverage = cover(usable, question, required)
        missing = [c for c in coverage if not c.covered]
        for item in missing:
            if item.wider_area_only:
                gaps.append(
                    f"for '{item.question}' only figures for the whole country or region were "
                    "found, not for the place asked about"
                )
            else:
                what = {"number": "a figure", "date": "a date", "person": "a name"}.get(
                    item.kind, "an answer"
                )
                gaps.append(f"no page read states {what} for '{item.question}'")
        sufficient = sufficient and not missing
    return Assessment(sufficient, len(read), sites, primary, len(fresh), duplicates, gaps, coverage)


_FAILURE_TEXT = {
    "not_configured": (
        "Web search is not configured in this Optimus installation, so nothing was searched "
        "online. The owner can add TAVILY_API_KEY, an Anthropic key with web search, or use "
        "the Gemini key (EZO_WEB_SEARCH_PROVIDER=gemini)."
    ),
    "auth": "The web search provider rejected Optimus's key, so nothing was searched online.",
    "quota": "The web search quota is used up for now, so nothing (more) was searched online.",
    "network": "The web search provider could not be reached (network problem).",
    "timeout": "The web search provider did not answer in time.",
    "invalid_response": "The web search provider sent an answer Optimus could not read.",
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
