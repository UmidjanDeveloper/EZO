"""The clauses of an official act that concern the owner's district, read without a model.

An act is cut into its numbered clauses ("3. …") or articles ("12-modda"); a clause counts
when it names the owner's region or district (strongest), or addresses local bodies — district
and city hokims, regional hokimiyats, the Karakalpakstan Council of Ministers, "joylarda",
mahallas. Each clause keeps its exact official wording, plus who the text names as
responsible and the deadline as the text writes it. Nothing is guessed: a missing addressee
or deadline stays empty.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from ezo_api.translation.translit import to_cyrillic

DEFAULT_REGION = "Navoiy viloyati, Xatirchi tumani"
MAX_CLAUSES = 8
EXCERPT_CHARS = 700

_APOS = str.maketrans({c: "'" for c in "‘’ʻʼ`´"})
_STOP = frozenset(
    {"viloyati", "viloyat", "tumani", "tuman", "shahri", "shahar", "va", "respublikasi"}
)

_NUMBERED = re.compile(r"^\s*(\d{1,3})\s*\.\s+\S")
_ARTICLE = re.compile(
    r"^\s*(\d{1,4})\s*[-–]\s*(?:modda|модда)\b|^\s*(?:статья|article)\s+(\d{1,4})\b", re.I
)

# Local bodies an act addresses (Uzbek Latin, Uzbek Cyrillic, Russian), with a short reason.
_LOCAL_BODIES: tuple[tuple[re.Pattern[str], str], ...] = (
    (
        re.compile(
            r"tuman(?:lar)?\s*(?:\(shahar(?:lar)?\)\s*|va\s+shahar(?:lar)?\s+)?hokim|"
            r"туман(?:лар)?\s*(?:\(шаҳар(?:лар)?\)\s*|ва\s+шаҳар(?:лар)?\s+)?ҳоким|"
            r"хокимият\w*\s+район|район\w*\s+(?:и\s+город\w*\s+)?хокимият"
        ),
        "tuman (shahar) hokimliklariga",
    ),
    (
        re.compile(
            r"viloyatlar\s+(?:va\s+toshkent\s+shahar\s+)?hokimlik|вилоятлар\s+(?:ва\s+тошкент\s+шаҳар\s+)?ҳокимлик|"
            r"хокимият\w*\s+област|qoraqalpog'iston\s+respublikasi\s+vazirlar\s+kengashi|"
            r"қорақалпоғистон\s+республикаси\s+вазирлар\s+кенгаши|совет\w*\s+министров\s+республики\s+каракалпакстан"
        ),
        "hududiy hokimliklarga",
    ),
    (re.compile(r"\bjoylarda\b|\bжойларда\b|\bна\s+местах\b"), "joylardagi ijro"),
    (re.compile(r"\bmahalla|\bмаҳалла|\bмахалл"), "mahallalar"),
    (re.compile(r"hokimlik|ҳокимлик|хокимият"), "hokimliklar"),
)

# Who the text makes responsible: "… zimmasiga yuklansin", "Mas'ul: …", and named bodies.
_ZIMMASIGA = re.compile(
    r"([^.;:]{3,220}?)\s+(?:zimmasiga|зиммасига)\s+(?:yuklan|юклан)|"
    r"(?:возложить\s+на|ответственн\w*\s*[:-])\s*([^.;]{3,220})",
    re.I,
)
_MASUL = re.compile(r"(?:mas'ul(?:lar)?|масъул(?:лар)?)\s*[:-]\s*([^.;\n]{3,200})", re.I)
_BODY = re.compile(
    r"(qoraqalpog'iston respublikasi vazirlar kengashi|"
    r"viloyatlar(?: va toshkent shahar)? hokimliklari|"
    r"tuman(?:lar)?\s*(?:\(shahar(?:lar)?\)\s*)?hokim(?:lik)?lari|"
    r"(?:[a-zʻo'g'\-]+\s){0,3}[a-zʻo'g'\-]+\s"
    r"(?:vazirligi|qo'mitasi|agentligi|inspeksiyasi|xizmati|markazi)|"
    r"қорақалпоғистон республикаси вазирлар кенгаши|вилоятлар(?: ва тошкент шаҳар)? ҳокимликлари|"
    r"туман(?:лар)?\s*(?:\(шаҳар(?:лар)?\)\s*)?ҳоким(?:лик)?лари|"
    r"(?:[а-яўқғҳ\-]+\s){0,3}[а-яўқғҳ\-]+\s(?:вазирлиги|қўмитаси|агентлиги|инспекцияси|хизмати|маркази))"
)

_MONTHS_LAT = r"yanvar|fevral|mart|aprel|may|iyun|iyul|avgust|sentabr|oktabr|noyabr|dekabr"
_MONTHS_CYR = r"январ|феврал|март|апрел|май|июн|июл|август|сентябр|октябр|ноябр|декабр"
_MONTHS_RU = r"январ|феврал|марта|апрел|ма[яй]|июн|июл|август|сентябр|октябр|ноябр|декабр"
_DEADLINE = re.compile(
    rf"\b20\d\d\s*[-–]?\s*yil\w*\s+\d{{1,2}}\s*[-–]?\s*(?:{_MONTHS_LAT})\w*|"
    rf"\b\d{{1,2}}\s*[-–]?\s*(?:{_MONTHS_LAT})\w*\s+20\d\d|"
    rf"\b20\d\d\s*[-–]?\s*йил\w*\s+\d{{1,2}}\s*[-–]?\s*(?:{_MONTHS_CYR})\w*|"
    rf"\bдо\s+\d{{1,2}}\s+(?:{_MONTHS_RU})\w*\s+20\d\d(?:\s+года)?|"
    r"\b\d{2}\.\d{2}\.20\d\d\b|"
    r"\b(?:bir|ikki|uch|to'rt|besh|olti|\d{1,2})\s+(?:oy|hafta|kun|yil)\w*\s+(?:muddatda|ichida)|"
    r"\b(?:бир|икки|уч|тўрт|беш|олти|\d{1,2})\s+(?:ой|ҳафта|кун|йил)\w*\s+(?:муддатда|ичида)|"
    r"\bв\s+(?:\w+)?(?:месячный|недельный|дневный|годичный)\s+срок|"
    r"\bhar\s+(?:chorak|oy|yil|hafta|yarim\s+yil)\w*|\bҳар\s+(?:чорак|ой|йил|ҳафта)\w*|"
    r"\b(?:ежеквартально|ежемесячно|ежегодно|еженедельно)\b|\bdoimiy\s+ravishda\b|\bдоимий\s+равишда\b",
    re.I,
)


@dataclass(slots=True)
class LocalClause:
    label: str  # "3-band", "12-modda"
    text: str  # the clause exactly as stored
    score: int
    reasons: list[str] = field(default_factory=list)
    responsible: str = ""
    deadline: str = ""

    @property
    def excerpt(self) -> str:
        if len(self.text) <= EXCERPT_CHARS:
            return self.text
        return self.text[:EXCERPT_CHARS].rsplit(" ", 1)[0] + " …"

    def as_dict(self) -> dict[str, object]:
        return {
            "label": self.label,
            "excerpt": self.excerpt,
            "reasons": self.reasons,
            "responsible": self.responsible,
            "deadline": self.deadline,
        }


def _norm(text: str) -> str:
    return text.translate(_APOS).lower()


def place_words(region: str) -> list[str]:
    """ "Navoiy viloyati, Xatirchi tumani" → Latin and Cyrillic stems of each place name."""
    out: list[str] = []
    for word in re.split(r"[\s,;]+", _norm(region)):
        if len(word) < 3 or word in _STOP:
            continue
        stem = word[:-1] if word.endswith(("iy", "y")) and len(word) > 4 else word
        cyr = to_cyrillic(stem).lower()
        for form in (stem, cyr, cyr.replace("ҳ", "х").replace("ў", "у").replace("қ", "к")):
            if form not in out:
                out.append(form)
    return out


def clauses(document: str) -> list[tuple[str, str]]:
    """(label, exact text) for each numbered clause or article; unit word follows the kind."""
    lines = [line.rstrip() for line in document.splitlines()]
    starts: list[tuple[int, str]] = []
    for index, line in enumerate(lines):
        bare = re.sub(r"^\s*#{1,6}\s+", "", line)
        article = _ARTICLE.match(bare)
        if article:
            starts.append((index, f"{article.group(1) or article.group(2)}-modda"))
            continue
        numbered = _NUMBERED.match(bare)
        if numbered:
            starts.append((index, f"{numbered.group(1)}-band"))
    out: list[tuple[str, str]] = []
    for position, (start, label) in enumerate(starts):
        end = starts[position + 1][0] if position + 1 < len(starts) else len(lines)
        body = "\n".join(re.sub(r"^\s*#{1,6}\s+", "", line) for line in lines[start:end]).strip()
        if body:
            out.append((label, body))
    return out


def responsible(text: str) -> str:
    original = " ".join(text.split()).translate(_APOS)
    norm = original.lower()
    if len(norm) != len(original):  # a rare letter whose lower case changes the length
        original = norm

    def cut(match: re.Match[str]) -> str:
        group = next(i for i in range(1, (match.lastindex or 0) + 1) if match.group(i))
        return original[match.start(group) : match.end(group)]

    for pattern in (_MASUL, _ZIMMASIGA):
        match = pattern.search(norm)
        if match:
            value = re.split(r"(?i)\b(?:nazorat qilish|назорат қилиш|контроль)\b", cut(match))[-1]
            return value.strip(" ,—-")[:200]
    named = list(dict.fromkeys(cut(m).strip() for m in _BODY.finditer(norm)))
    return "; ".join(named[:3])[:200]


def deadline(text: str) -> str:
    match = _DEADLINE.search(" ".join(text.split()))
    if not match:
        return ""
    value = match.group(0)
    after = text[text.find(value) + len(value) :][:12] if value in text else ""
    suffix = re.match(r"\s*(?:gacha|ga qadar|гача|га қадар)", after)
    return (value + (suffix.group(0) if suffix else "")).strip()


def local_clauses(document: str, region: str = "") -> list[LocalClause]:
    """The act's clauses that concern the owner's district, most relevant first."""
    places = place_words(region or DEFAULT_REGION)
    found: list[tuple[int, int, LocalClause]] = []
    for order, (label, body) in enumerate(clauses(document)):
        norm = _norm(body)
        score = 0
        reasons: list[str] = []
        named = [p for p in places if re.search(rf"(?<![\w]){re.escape(p)}", norm)]
        if named:
            score += 5
            reasons.append("hududingiz nomi: " + ", ".join(named[:2]))
        for pattern, reason in _LOCAL_BODIES:
            if pattern.search(norm):
                score += 3 if not reasons or reason != "hokimliklar" else 1
                reasons.append(reason)
                break
        if score < 3:
            continue
        found.append(
            (
                -score,
                order,
                LocalClause(
                    label=label,
                    text=body,
                    score=score,
                    reasons=reasons,
                    responsible=responsible(body),
                    deadline=deadline(body),
                ),
            )
        )
    found.sort(key=lambda item: (item[0], item[1]))
    return [clause for _, _, clause in found[:MAX_CLAUSES]]


_REPEALED_BY = re.compile(
    r"([^\n]{0,200}(?:kuchini yo'qotgan|кучини йўқотган|утратил\w* силу)[^\n]{0,200})", re.I
)


_DECLARES = re.compile(
    r"deb\s+hisoblansin|деб\s+ҳисоблансин|признать\s+утратившим|признан\w*\s+утратившим", re.I
)


_LABEL = re.compile(r"^\s*(?:holati|ҳолати|статус|состояние|status)\s*[:\-–]", re.I)


def repeal_notice(document: str) -> str | None:
    """The act's own notice that it lost force ("… qarori bilan kuchini yo'qotgan"), from the
    head of its stored text; None when the head holds none. Laws declare other acts repealed in
    their body, so only the first lines are read."""
    for line in document.splitlines()[:12]:
        line = line.translate(_APOS)
        if _NUMBERED.match(line) or _DECLARES.search(line) or _LABEL.match(line):
            continue  # "3. PQ-5 kuchini yo'qotgan deb hisoblansin" repeals another act
        match = _REPEALED_BY.search(line)
        if match:
            return " ".join(match.group(1).split())[:400]
    return None
