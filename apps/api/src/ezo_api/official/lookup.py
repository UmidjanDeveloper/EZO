"""Finding the act a question names on LEX.UZ ("Mehnat kodeksi bo'yicha …",
"Davlat fuqarolik xizmati to'g'risidagi qonunda …").

The name is taken from the question's own words (Latin or Cyrillic), searched in LEX.UZ's
title search and matched against the base act: amendment laws ("… ўзгартириш ва қўшимчалар
киритиш тўғрисида"), approval laws and court decisions about one article are skipped, and an
act LEX.UZ marks as in force wins over one that lost force. Nothing is guessed: no match, no act.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

from ezo_api.core.text import normalize
from ezo_api.official.lexuz import LexUzConnector, SearchHit
from ezo_api.translation.translit import to_cyrillic

# Accept only the official host and a complete numeric document path.
_LEXUZ_LINK = re.compile(
    r"(?<![\w./@-])(?:https?://)?(?:www\.)?lex\.uz/((?:ru|uz)/)?docs/(-?[1-9]\d{0,9})"
    r"(?![\w/-])(?=$|[\s?#),.!;:»])",
    re.IGNORECASE,
)


def lexuz_document_link(text: str) -> tuple[str, str] | None:
    match = _LEXUZ_LINK.search(text)
    if match is None:
        return None
    return match[2].lstrip("-"), "ru" if (match[1] or "").lower() == "ru/" else "uz"


_W = r"[\w'ʻ‘’`ʼ-]+"
_CODE = re.compile(rf"((?:{_W}\s+){{0,4}}?)(kodeks|кодекс)\w*", re.IGNORECASE)
_LAW = re.compile(
    rf"((?:[«\"“„]?{_W}\s+){{1,7}}?)(to'g'risida|тўғрисида|haqida|ҳақида)[»\"”]?\w*\s+"
    r"(qonun|қонун)\w*",
    re.IGNORECASE,
)
_FILLER = frozenset(
    "menga bizga sizga bu shu ushbu o'sha qaysi qanday nima yangi amaldagi hozirgi "
    "ezo iltimos ayt aytib tushuntir bo'yicha boyicha uchun va yoki hamda "
    "ўзбекистон узбекистон o'zbekiston uzbekistan республикаси respublikasi "
    "республикасининг respublikasining".split()
)
_NOT_BASE = re.compile(
    r"ўзгартиш|ўзгартириш|қўшимча|тасдиқлаш|муносабати билан|моддас|амалга ошириш|"
    r"қўллаш|татбиқ|изоҳ|шарҳ"
)


@dataclass(frozen=True, slots=True)
class NamedAct:
    kind: str
    """"code" or "law"."""
    words: tuple[str, ...]
    """The name's words in the user's spelling, filler words removed."""

    def queries(self) -> list[str]:
        """Search texts, longest first (a leading stray word is dropped on each retry)."""
        out = []
        for start in range(len(self.words)):
            name = " ".join(self.words[start:])
            out.append(f"{name} кодекси" if self.kind == "code" else f"{name} тўғрисида")
        if self.kind == "code" and not out:
            return []
        return out[:3]


# Codes asked for in Russian or English: LEX.UZ keeps their titles in Uzbek ("Меҳнат кодекси").
# Longer stems first ("уголовно-процессуальн" before "уголовн").
_FOREIGN_CODES = (
    ("уголовно-процессуальн", "жиноят-процессуал"),
    ("уголовно-исполнительн", "жиноят-ижроия"),
    ("гражданско-процессуальн", "фуқаролик процессуал"),
    ("хозяйственно-процессуальн", "иқтисодий процессуал"),
    ("экономическ", "иқтисодий процессуал"),
    ("трудов", "меҳнат"),
    ("семейн", "оила"),
    ("налогов", "солиқ"),
    ("гражданск", "фуқаролик"),
    ("уголовн", "жиноят"),
    ("земельн", "ер"),
    ("жилищн", "уй-жой"),
    ("таможенн", "божхона"),
    ("бюджетн", "бюджет"),
    ("градостроительн", "шаҳарсозлик"),
    ("воздушн", "ҳаво"),
    ("labou?r", "меҳнат"),
    ("family", "оила"),
    ("tax", "солиқ"),
    ("civil", "фуқаролик"),
    ("criminal", "жиноят"),
    ("land", "ер"),
    ("housing", "уй-жой"),
    ("customs", "божхона"),
    ("budget", "бюджет"),
)
_FOREIGN_CODE = re.compile(
    r"\b(" + "|".join(stem for stem, _ in _FOREIGN_CODES) + r")\w*[\s,]+(?:\w+\s+)?(?:кодекс|code)",
    re.IGNORECASE,
)


_ADMINISTRATIVE = re.compile(
    r"административн\w*\s+ответственност|administrative\s+(liability|responsibility|offen[cs]es)",
    re.IGNORECASE,
)


def _foreign_code(norm: str) -> NamedAct | None:
    """ "Трудовой кодекс", "статья 131 Трудового кодекса", "Labour Code" → Меҳнат кодекси."""
    if _ADMINISTRATIVE.search(norm) and re.search(r"кодекс|code", norm, re.IGNORECASE):
        return NamedAct("code", ("маъмурий", "жавобгарлик", "тўғрисидаги"))
    found = _FOREIGN_CODE.search(norm)
    if found is None:
        return None
    word = found.group(1).lower()
    for stem, uzbek in _FOREIGN_CODES:
        if re.fullmatch(stem, word):
            return NamedAct("code", tuple(uzbek.split()))
    return None


def named_act(text: str) -> NamedAct | None:
    norm = normalize(text)
    foreign = _foreign_code(norm)
    if foreign is not None:
        return foreign
    for kind, pattern in (("law", _LAW), ("code", _CODE)):
        found = pattern.search(norm)
        if not found:
            continue
        words = [w.lstrip('«"“„') for w in found.group(1).split()]
        words = [w for w in words if w.strip("'ʻ‘’`ʼ-") not in _FILLER]
        words = [w.rstrip(",.:;") for w in words if len(w) > 1]
        if kind == "code" and not words:
            continue
        if words:
            return NamedAct(kind, tuple(words[-6:]))
    return None


def _base_act(hit: SearchHit, kind: str) -> bool:
    title = hit.title.lower()
    if _NOT_BASE.search(title):
        return False
    return title.rstrip(' .»"').endswith("кодекси") if kind == "code" else "тўғрисида" in title


async def find_act(connector: LexUzConnector, client: Any, act: NamedAct) -> SearchHit | None:
    """The base act LEX.UZ lists for this name, in force first; None when nothing matches."""
    # Exact phrase first: a base act's title is buried under amendments and court decisions
    # in the newest-first plain search. Then the plain search for looser wording.
    attempts = [(q, True) for q in act.queries()[:2]] + [(act.queries()[0], False)]
    for query, exact in attempts:
        found = await connector.search(client, query, exact=exact)
        hits = [h for h in found if _base_act(h, act.kind)]
        want = to_cyrillic(query).lower()
        named = [h for h in hits if want in h.title.lower()]

        def rank(hit: SearchHit, want: str = want) -> tuple[bool, bool, int]:
            # The act whose own title IS the name (not a resolution quoting it) comes first,
            # then in force over lost force, then the shortest title.
            own = hit.title.lower().strip(' «»"').endswith(want)
            return (not own, hit.status != "in_force", len(hit.title))

        ranked = sorted(named, key=rank)
        if ranked:
            return ranked[0]
    return None


# Official numbers as people type them: "O'RQ-682", "ЎРҚ 682", "ЗРУ-682", "PF-60", "ПҚ–5".
_ACT_NUMBER = re.compile(
    r"(?<!\w)(o['ʻ‘’`ʼ]?rq|ўрқ|орқ|зру|zru|lru|pf|пф|уп|pq|пқ|пп|vmq|вмқ|пкм)"
    r"\s*[-–—№]?\s*(\d{1,5}(?:-[ivx]+\b)?)(?!\w)(?!-\d)",
    re.IGNORECASE,
)
# Russian series name the same acts as the Uzbek ones LEX.UZ keeps titles in.
_SERIES = {"ОРҚ": "ЎРҚ", "ЗРУ": "ЎРҚ", "ЛРУ": "ЎРҚ", "УП": "ПФ", "ПП": "ПҚ", "ПКМ": "ВМҚ"}
_ARTICLE = re.compile(
    r"(?<![\d.])(\d{1,4})\s*-?\s*(?:modda|модда)|(?:статья|статьи|статье|статью|article|ст\.)\s*(\d{1,4})",
    re.IGNORECASE,
)


_SPOKEN_NUMBER = re.compile(
    r"\b(prezident(?:ning)?|vazirlar mahkamasi(?:ning)?|президент(?:нинг)?"
    r"|вазирлар маҳкамаси(?:нинг)?)"
    r"\s+(?:\d{4}[- ](?:yil|йил)\w*\s+)?(\d{1,5})\s*[-– ]?\s*(?:son|сон)(?:li|ли)?"
    r"\s+(qaror|қарор|farmon|фармон)",
    re.I,
)


def constitution_scope(text: str) -> tuple[str, str] | None:
    """Resolve the domestic Constitution itself, not a law amending it."""
    if act_number(text) or re.search(r"qonun|қарор|qaror|қонун|kodeks|кодекс|закон", text, re.I):
        return None
    match = re.search(
        r"\b(?:konstitutsiya|konstitusiya|конституция|конституци[иею]|constitution\b)", text, re.I
    )
    if match:
        # Only bare requests and explicitly domestic names. Do not turn
        # another country's constitution into an Uzbek citation.
        prefix = normalize(text[: match.start()]).strip(" ,.")
        allowed = re.fullmatch(
            r"(?:(?:hamroh|menga|iltimos|bizga|yangi|amaldagi|lex\.?uzdan|"
            r"o'zbekiston|uzbekiston|respublikasi(?:ning)?|ўзбекистон|республикаси|"
            r"статья \d+|article \d+|of|the|uzbekistan)[ ,.]*?)*",
            prefix,
        )
        if allowed and not re.search(r"\bof\s+(?!uzbekistan\b)", text[match.end() :], re.I):
            return "6445145", "ru" if re.search(r"\bстать", text, re.I) else "uz"
    return None


def act_number(text: str) -> str | None:
    """The official number a text names, in one comparable form ("ЎРҚ-682"); None if none."""
    match = _ACT_NUMBER.search(text or "")
    if match is None:
        spoken = _SPOKEN_NUMBER.search(text or "")
        if not spoken:
            return None
        cabinet = spoken[1].lower().startswith(("vazirlar", "вазирлар"))
        decree = spoken[3].lower() in ("farmon", "фармон")
        if cabinet and decree:
            return None
        prefix = "ВМҚ" if cabinet else "ПФ" if decree else "ПҚ"
        return f"{prefix}-{spoken[2]}"
    series = to_cyrillic(re.sub(r"['ʻ‘’`ʼ]", "'", match[1])).upper().replace("'", "")
    return f"{_SERIES.get(series, series)}-{match[2].upper()}"


def article_number(text: str) -> int | None:
    """The article a question asks about ("3-moddasi", "3-модда", "статья 3")."""
    match = _ARTICLE.search(text or "")
    if match is None:
        return None
    return int(match[1] or match[2])


def article_heading(heading: str, article: int) -> bool:
    """Whether a chunk heading opens that article ("3-модда. …", "Статья 3. …")."""
    return bool(
        re.match(rf"\s*(?:{article}\s*-\s*(?:модда|modda)|статья\s+{article})\b", heading, re.I)
    )


_YEAR = re.compile(r"(?<![\d№–—-])(199\d|20\d\d)(?![\d-])")
_LISTED_DATE = re.compile(r"\b\d{2}\.\d{2}\.(\d{4})\b")


def act_year(text: str) -> int | None:
    """The year a question gives for an act ("2022 yildagi PF-60", "ПҚ-60 от 2024 г.")."""
    match = _YEAR.search(text or "")
    return int(match[1]) if match else None


def listed_year(hit: SearchHit) -> int | None:
    """The adoption year LEX.UZ's list shows for an act ("…, 28.01.2022 йилдаги ПФ-60-сон")."""
    match = _LISTED_DATE.search(hit.details or "")
    return int(match[1]) if match else None


def listed_number_is(hit: SearchHit, number: str) -> bool:
    """Whether LEX.UZ's list line is the act with this official number ("ПФ-60")."""
    series, _, digits = number.partition("-")
    details = (hit.details or "").upper().replace("–", "-").replace("—", "-")
    if series == "ВМҚ":
        # The Cabinet's resolutions are listed by their bare number: "… қарори, … 60-сон".
        return "ВАЗИРЛАР МАҲКАМАСИ" in details and bool(
            re.search(rf"(?<![\w-]){re.escape(digits)}-СОН", details)
        )
    return bool(re.search(rf"(?<![\w-]){re.escape(series)}-{re.escape(digits)}-СОН", details))


async def find_by_number(
    connector: LexUzConnector, client: Any, number: str, year: int | None = None
) -> tuple[SearchHit | None, list[SearchHit]]:
    """The act LEX.UZ lists under this official number (in that year, when given), and the
    other acts that share the number in other years. Numbers restart each year for some
    series, so without a year the newest act is taken and the others are reported."""
    digits = re.match(r"\d+", number.partition("-")[2])
    if digits is None:
        return None, []
    hits = [
        h for h in await connector.search_number(client, digits[0]) if listed_number_is(h, number)
    ]
    if year is not None:
        dated = [h for h in hits if listed_year(h) == year]
        return (dated[0], []) if dated else (None, hits)
    return (hits[0], hits[1:]) if hits else (None, [])


# Where an article or a numbered clause ends: the next article, chapter, section or clause.
_NEXT_ARTICLE = re.compile(
    r"^\s*(?:\d{1,4}(?:\d|-\d+)*\s*-\s*(?:модда|modda)\b|статья\s+\d|\d{1,3}\s*-\s*(?:боб|bob)\b"
    r"|глава\s+\d|[IVXLC]+\s+(?:бўлим|bo'lim|раздел)|(?:[\dIVXLC]+-)?(?:бўлим|bo'lim)\b)",
    re.IGNORECASE,
)
_CLAUSE = re.compile(
    r"(?<![\d.])(\d{1,3})\s*-\s*(?:band|банд|bandi|банди)\w*|(?:пункт\w*|п\.)\s*(\d{1,3})\b",
    re.IGNORECASE,
)
MAX_VERBATIM_CHARS = 12_000


def clause_number(text: str) -> int | None:
    """The numbered clause a question asks about ("3-bandi", "3-банд", "пункт 3")."""
    match = _CLAUSE.search(text or "")
    if match is None:
        return None
    return int(match[1] or match[2])


_MARK = re.compile(r"^\s*(?:#{1,6}\s+)+")


def _plain_lines(document: str) -> list[str]:
    """The stored text's paragraphs without Hamroh's own Markdown heading marks ("## "):
    the official words and punctuation stay exactly as LEX.UZ publishes them."""
    return [_MARK.sub("", line).strip() for line in (document or "").splitlines() if line.strip()]


def _piece(lines: list[str], start: int, end: int) -> str | None:
    piece = "\n".join(lines[start:end]).strip()
    return piece if piece and len(piece) <= MAX_VERBATIM_CHARS else None


def article_text(document: str, article: int) -> str | None:
    """One article of an act's official text, exactly as stored: from its heading
    ("3-модда. …") up to the next article, chapter or section heading."""
    lines = _plain_lines(document)
    for start, line in enumerate(lines):
        if article_heading(line, article):
            end = start + 1
            while end < len(lines) and not _NEXT_ARTICLE.match(lines[end]):
                end += 1
            return _piece(lines, start, end)
    return None


def clause_text(document: str, clause: int) -> str | None:
    """One numbered clause of a decree or resolution ("3. …"), exactly as stored, with its
    sub-items ("а) …") up to the next numbered clause."""
    lines = _plain_lines(document)
    opens = re.compile(rf"^{clause}\s*\.\s+\S")
    nxt = re.compile(r"^\d{1,3}\s*\.\s+\S")
    for start, line in enumerate(lines):
        if opens.match(line):
            end = start + 1
            while (
                end < len(lines)
                and not nxt.match(lines[end])
                and not _NEXT_ARTICLE.match(lines[end])
            ):
                end += 1
            return _piece(lines, start, end)
    return None


def whole_text(document: str) -> str | None:
    """An act's whole official text exactly as stored (without Hamroh's heading marks), or
    None when it is too long to show at once."""
    lines = _plain_lines(document)
    return _piece(lines, 0, len(lines))
