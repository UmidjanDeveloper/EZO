"""What a question needs before Optimus may answer it: sources, fresh sources, a place.

Rule-based and transparent, like `core.intent`:

- `needs_grounding`: a factual lookup about the world ("Xatirchi haqida ma'lumot ber",
  "Xatirchida nechta maktab bor?", "Navoiy viloyati hokimi kim?", "bugungi yangiliklar")
  that must be answered from sources, not from the model's memory.
- `freshness`: "news" (dated reports from the last days are required), "volatile" (numbers,
  prices and office holders change: every figure needs its date, but the current official
  source counts, not only last week's news), "stable" (history, geography) or None.
- `place_context`: a known place of Navoiy region with its official name, region and
  Russian/English names for searching. "Xatirchi" alone usually means Xatirchi district of
  Navoiy region; Optimus says that it assumed this.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from ezo_api.core.text import normalize

Freshness = str  # "news" | "volatile" | "stable"

_LOOKUP = re.compile(
    r"(\bhaqida\b.{0,30}\b(ma'?lumot|malumot|gapir|aytib ber|so'zlab ber)|"
    r"\bma'?lumot (ber|kerak|top)|\btarixi(ni)?\b|\bqayerda joylashgan|"
    r"\bnech(a|ta|anchi)\b|\bqancha\b|\baholisi\b|\bmaydoni\b|"
    r"\b(hokimi|rahbari|raisi|vaziri|direktori|boshlig'i)\b.{0,15}\bkim\b|\bkim\b.{0,25}"
    r"\b(hokim|rahbar|rais|vazir|direktor|boshliq)|"
    r"\byangilik|\bbugungi (xabar|voqea)|"
    r"\btell me about\b|\bwhat is the (population|area|capital)\b|\bhow many\b|"
    r"\bwho is the (mayor|governor|head|minister|director|hokim)\b|\b(latest|today'?s) news\b|"
    r"\bрасскажи (мне )?(о|об|про)\b|\bинформаци\w* (о|об|про)\b|\bсколько\b|\bнаселени|"
    r"\bкто (сейчас )?(хоким|глава|министр|директор|руководител)|\bновост|"
    r"\bҳақида\b.{0,30}\bмаълумот|\bнечта\b|\bқанча\b|\bаҳолиси|\bянгилик)"
)
# Asking for news or events: dated reports from the last days are the evidence.
_NEWS = re.compile(
    r"(\byangilik|\bxabar(lar)?\b|\bvoqea|\bnima bo'ldi|\bnima sodir|\bso'nggi xabar|"
    r"\boxirgi xabar|\bnews\b|\bheadlines?\b|\bwhat happened\b|\bнов(ост|ое)|"
    r"\bчто (произошло|случилось)|\bсобыти|\bянгилик|\bвоқеа|\bнима бўлди)"
)
# "Now/today" alone: news only when the question is not about a figure, a price or an
# office holder ("Xatirchi hozirgi hokimi kim?" needs the current official source, not a
# news-only search of the last days).
_NOW_WORDS = re.compile(
    r"(\bbugun(gi)?\b|\bhozir(gi)?\b|\bshu hafta|\btoday\b|\bthis week\b|\bсегодня|"
    r"\bна этой неделе|\bбугун)"
)
_VOLATILE = re.compile(
    r"(\bnech(a|ta)\b|\bqancha\b|\baholi|\bstatistik|\bko'rsatkich|\bhokimi\b|\brahbari\b|"
    r"\bkim\b|\bhozirgi\b|\bamaldagi\b|\bjoriy\b|\bnarx|\bkurs\b|"
    r"\bhow many\b|\bpopulation\b|\bwho is\b|\bcurrent\b|\bprice|\brate\b|"
    r"\bсколько\b|\bнаселени|\bкто\b|\bтекущ|\bцен[аы]|\bкурс\b|\bнечта\b|\bқанча\b)"
)


@dataclass(frozen=True, slots=True)
class PlaceContext:
    name: str
    """Official name, e.g. "Xatirchi tumani"."""
    region: str
    search_names: tuple[str, ...]
    """Names to search with, in Uzbek, Russian and English."""
    assumption: str
    """The short sentence Optimus says when the question only gave the bare name."""


@dataclass(frozen=True, slots=True)
class QuestionContext:
    needs_sources: bool
    freshness: Freshness | None
    place: PlaceContext | None
    extra_queries: list[str] = field(default_factory=list)


def _district(uz: str, ru: str, en: str) -> PlaceContext:
    return PlaceContext(
        name=f"{uz} tumani",
        region="Navoiy viloyati",
        search_names=(f"{uz} tumani Navoiy viloyati", f"{ru} район Навоийской области", en),
        assumption=(
            f"Savolda «{uz}» deyilgan: odatda Navoiy viloyatidagi {uz} tumani nazarda tutiladi, "
            "shu taxmin bilan izlandi."
        ),
    )


# Word starts of the districts of Navoiy region (Latin and Cyrillic, with common spellings).
_PLACES: tuple[tuple[tuple[str, ...], PlaceContext], ...] = (
    (
        ("xatirchi", "hatirchi", "khatirchi", "khatyrchi", "хатирчи", "хатырчи"),
        _district("Xatirchi", "Хатырчинский", "Khatyrchi district, Navoi region"),
    ),
    (
        ("karmana", "кармана"),
        _district("Karmana", "Карманинский", "Karmana district, Navoi region"),
    ),
    (
        ("nurota", "nurata", "нурота", "нурата"),
        _district("Nurota", "Нуратинский", "Nurata district, Navoi region"),
    ),
    (
        ("qiziltepa", "kiziltepa", "қизилтепа", "кызылтепа"),
        _district("Qiziltepa", "Кызылтепинский", "Kyzyltepa district, Navoi region"),
    ),
    (
        ("navbahor", "навбаҳор", "навбахор"),
        _district("Navbahor", "Навбахорский", "Navbahor district, Navoi region"),
    ),
    (
        ("konimex", "kanimekh", "конимех", "канимех"),
        _district("Konimex", "Канимехский", "Kanimekh district, Navoi region"),
    ),
    (
        ("tomdi", "tamdy", "томди", "тамды"),
        _district("Tomdi", "Тамдынский", "Tamdy district, Navoi region"),
    ),
    (
        ("uchquduq", "uchkuduk", "учқудуқ", "учкудук"),
        _district("Uchquduq", "Учкудукский", "Uchkuduk district, Navoi region"),
    ),
)
_REGION_WORDS = re.compile(r"\b(navoiy|navoi|навоий|навои)\b")


def place_context(text: str) -> PlaceContext | None:
    lowered = normalize(text)
    for starts, place in _PLACES:
        if any(re.search(rf"\b{re.escape(start)}", lowered) for start in starts):
            return place
    return None


def freshness(text: str) -> Freshness | None:
    lowered = normalize(text)
    if _NEWS.search(lowered):
        return "news"
    if _VOLATILE.search(lowered):
        return "volatile"
    if _NOW_WORDS.search(lowered):
        return "news"
    if _LOOKUP.search(lowered):
        return "stable"
    return None


def needs_grounding(text: str) -> bool:
    """A factual lookup about the world (not chat, not a task on the user's files)."""
    lowered = normalize(text)
    if len(lowered) > 600:
        return False  # long texts are tasks (edit, summarise, translate), not lookups
    return bool(_LOOKUP.search(lowered))


def understand(text: str) -> QuestionContext:
    place = place_context(text)
    fresh = freshness(text)
    extra: list[str] = []
    if place is not None:
        # The question's own words go with the Uzbek name; the Russian and English names
        # find what local and international sites publish under them.
        uz, ru, en = place.search_names
        topic = _topic_words(text, place)
        extra.append(f"{uz} {topic}".strip())
        if fresh == "news":
            extra += [f"{place.name} yangiliklari", f"{ru} новости"]
        else:
            extra += [ru, en]
    return QuestionContext(
        needs_sources=needs_grounding(text) or place is not None,
        freshness=fresh,
        place=place,
        extra_queries=extra,
    )


_FILLER = re.compile(
    r"\b(haqida|ma'?lumot|malumot|ber(ing)?|menga|iltimos|qanday|nima|bor|tumani|tumanida|"
    r"tumanidagi|viloyati|tell|me|about|please|расскажи|про|о|об|мне|пожалуйста)\b"
)


def _topic_words(text: str, place: PlaceContext) -> str:
    """The rest of the question without the place name and filler words."""
    lowered = normalize(text)
    for starts, candidate in _PLACES:
        if candidate is place:
            for start in starts:
                lowered = re.sub(rf"\b{re.escape(start)}\w*", " ", lowered)
    lowered = _REGION_WORDS.sub(" ", lowered)
    lowered = _FILLER.sub(" ", lowered)
    lowered = re.sub(r"[^\w' -]+", " ", lowered)
    return " ".join(lowered.split())[:120]
