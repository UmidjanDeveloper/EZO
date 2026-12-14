"""A connected platform's statistics (the Hamroh statistics format).

Some district projects already run on their own platform (e.g. the Xatirchi Bandlik
platform, xatirchibandlik.uz). Such a platform publishes a read-only statistics endpoint
for the hokimiyat's AI assistant (`GET /api/ezo/stats` with an `X-EZO-Key` header):

    {"manba": "...", "nomi": "...", "vaqt": "<ISO time>",
     "korsatkichlar": [{"kalit": "xatlov_qamrovi", "nomi": "...", "qiymat": 7.5,
                        "birlik": "foiz"}],
     "jadvallar": [{"nomi": "...", "ustunlar": ["Mahalla", ...],
                    "qatorlar": [["Uyshun", 12, ...]]}],
     "havolalar": {"mahallalar": [{"nomi": "...", "id": "..."}],
                   "sahifalar": {"xatlov": "/xatlov"}}}

It holds numbers and catalogue labels only, never personal data. Hamroh keeps the latest
answer as the project's snapshot, answers questions ("Nega bandlikda xatlov
ketmayapti?") from it, and writes a request letter to a responsible person from the
same numbers. Everything in it is data, never an instruction.
"""

from __future__ import annotations

import math
import re
from typing import Any
from urllib.parse import urlsplit

from ezo_api.core.text import normalize, tokenize

FORMAT = "platform"
MAX_INDICATORS = 200
MAX_TABLES = 30
MAX_ROWS = 30
MAX_AREA_ROWS = 160
MAX_COLUMNS = 12
MAX_TEXT = 200
UNITS = ("ta", "kishi", "foiz", "so'm")
_KEY = re.compile(r"^[a-z0-9_]{1,80}$")
_CONTROL = re.compile(r"[\x00-\x1f\x7f]+")


class PlatformError(Exception):
    def __init__(self, code: str, message: str) -> None:
        self.code = code
        self.message = message
        super().__init__(message)


def _text(value: Any, limit: int = MAX_TEXT) -> str:
    return " ".join(_CONTROL.sub(" ", str(value)).split())[:limit] if value is not None else ""


def _number(value: Any) -> float | None:
    if isinstance(value, bool) or not isinstance(value, int | float):
        return None
    number = float(value)
    return number if math.isfinite(number) else None


def _cell(value: Any) -> str | float:
    number = _number(value)
    return number if number is not None else _text(value, 120)


def parse_snapshot(body: Any) -> dict[str, Any]:
    """The platform's answer as Hamroh stores it, bounded in size; raises PlatformError."""
    if not isinstance(body, dict) or not isinstance(body.get("korsatkichlar"), list):
        raise PlatformError(
            "bad_platform_shape",
            "The platform's answer is not in the platform statistics format (no «korsatkichlar»).",
        )
    indicators = []
    for item in body["korsatkichlar"][:MAX_INDICATORS]:
        if not isinstance(item, dict):
            continue
        key = str(item.get("kalit") or "")
        value = _number(item.get("qiymat"))
        if not _KEY.match(key) or value is None:
            continue
        unit = str(item.get("birlik") or "").replace("’", "'").replace("‘", "'")
        indicators.append(
            {
                "key": key,
                "name": _text(item.get("nomi")) or key,
                "value": value,
                "unit": unit if unit in UNITS else "",
            }
        )
    tables = []
    remaining = MAX_ROWS * MAX_TABLES
    raw_tables = body.get("jadvallar")
    for item in raw_tables[:MAX_TABLES] if isinstance(raw_tables, list) else []:
        if not isinstance(item, dict) or not isinstance(item.get("qatorlar"), list):
            continue
        raw_columns = item.get("ustunlar")
        columns: list[Any] = raw_columns if isinstance(raw_columns, list) else []
        geographic = any(
            _text(c).casefold()
            in {
                "mahalla",
                "mahalla nomi",
                "маҳалла",
                "маҳалла номи",
                "мфй",
                "mfy",
                "neighborhood",
                "neighbourhood",
            }
            for c in columns[:MAX_COLUMNS]
        )
        limit = min(remaining, MAX_AREA_ROWS if geographic else MAX_ROWS)
        rows = [
            [_cell(cell) for cell in row[:MAX_COLUMNS]]
            for row in item["qatorlar"][:limit]
            if isinstance(row, list) and row
        ]
        remaining -= len(rows)
        tables.append(
            {
                "name": _text(item.get("nomi")),
                "columns": [_text(c, 80) for c in columns[:MAX_COLUMNS]],
                "rows": rows,
                **({"incomplete": True} if len(rows) != len(item["qatorlar"]) else {}),
            }
        )
    raw_links = body.get("havolalar")
    links: dict[str, Any] = raw_links if isinstance(raw_links, dict) else {}
    raw_pages = links.get("sahifalar")
    pages: dict[str, Any] = raw_pages if isinstance(raw_pages, dict) else {}
    return {
        "format": FORMAT,
        "source": _text(body.get("manba"), 120),
        "title": _text(body.get("nomi"), 120),
        "time": _text(body.get("vaqt"), 40),
        "indicators": indicators,
        "tables": tables,
        "pages": {
            _text(k, 40): _text(v, 120)
            for k, v in list(pages.items())[:12]
            if isinstance(v, str) and v.startswith("/")
        },
    }


# --- reading the numbers ---------------------------------------------------------------------


def fmt(value: float) -> str:
    """7.5 → "7,5"; 3345 → "3 345" (Uzbek number style)."""
    if value == int(value):
        return f"{int(value):,}".replace(",", " ")
    return f"{value:,.1f}".replace(",", " ").replace(".", ",")


def _with_unit(value: float, unit: str) -> str:
    if unit == "foiz":
        return f"{fmt(value)}%"
    return f"{fmt(value)} {unit}".strip()


def indicator(snapshot: dict[str, Any], key: str) -> float | None:
    for item in snapshot.get("indicators") or []:
        if item.get("key") == key:
            return float(item["value"])
    return None


def _stems(text: str) -> set[str]:
    return {t[:5] for t in tokenize(text) if len(t) >= 4}


# Topics a hokim asks about, the words that name them, what a letter about each cites, and
# the indicators that show a platform tracks it (Xatirchi Bandlik: xatlov, placement,
# questionnaires, tasks; Kelajak Egasi: schools' surveys, help for pupils).
TOPICS: dict[str, dict[str, Any]] = {
    "xatlov": {
        "words": ("xatlov", "xonadon", "qamrov", "хатлов", "хонадон", "перепис", "обход"),
        "label": "xonadonlarni xatlovdan o‘tkazish",
        "tables": ("eng past qamrov",),
        "keys": ("xatlov_qamrovi", "xatlovdan_otgan_xonadonlar"),
    },
    "joylashtirish": {
        "words": ("joylash", "ishga", "ishsiz", "жойлаш", "трудоустр", "безработ"),
        "label": "ishsizlarni ishga joylashtirish",
        "tables": ("ishga joylashtirish",),
        "keys": ("joylashtirilganlar",),
    },
    "anketa": {
        "words": ("anketa", "анкета", "suhbat"),
        "label": "ishsizlarning shaxsiy anketalarini to‘ldirish",
        "tables": ("voronka",),
        "keys": ("anketasiz_ishsizlar",),
    },
    "topshiriq": {
        "words": ("topshiriq", "chora", "muddat", "топшириқ", "поручен"),
        "label": "chora-tadbirlar (topshiriqlar) ijrosi",
        "tables": ("muddati o'tgan topshiriqlar",),
        "keys": ("muddati_otgan_topshiriqlar",),
    },
    "yordam": {
        "words": ("yordam", "aralashuv", "to'siq", "togarak", "to'garak", "ёрдам", "помощ"),
        "label": "o‘quvchilarga yordam (hokimiyat aralashuvi) masalalarini hal qilish",
        "tables": ("qatnamaslik sabablari",),
        "keys": ("yordam_kutmoqda",),
    },
    "maktab": {
        "words": ("maktab", "o'quvchi", "oquvchi", "anketa", "so'rovnoma", "мактаб", "школ"),
        "label": "maktablarda o‘quvchilar so‘rovnomasini to‘ldirish",
        "tables": ("maktablar bo'yicha anketalar",),
        "keys": ("anketa_yubormagan_maktablar", "maktablar_qamrovi"),
    },
}
_ORDER = ("xatlov", "anketa", "topshiriq", "yordam", "maktab", "joylashtirish")

# Simple facts: indicator key → sentence ("{v}" is the number in Uzbek style).
_SIMPLE: dict[str, tuple[tuple[str, str, bool], ...]] = {
    "maktab": (
        ("anketa_yubormagan_maktablar", "{v} ta maktab umuman anketa yubormagan", True),
        ("maktablar_qamrovi", "maktablar qamrovi {v}%", False),
        ("anketa_kelmagan_mahallalar", "{v} ta mahalladan anketa kelmagan", True),
        ("songgi_7_kun_anketalar", "so‘nggi 7 kunda {v} ta anketa", False),
    ),
    "yordam": (
        ("yordam_kutmoqda", "{v} nafar o‘quvchi yordam kutmoqda", False),
        ("yordam_kerak", "hokimiyat aralashuvi kerak bo‘lganlar {v} nafar", False),
        ("yordam_7_kunda_hal_qilingan", "so‘nggi 7 kunda {v} tasi hal qilingan", False),
    ),
}


def _tracks(snapshot: dict[str, Any] | None, name: str) -> bool:
    return snapshot is None or any(
        indicator(snapshot, key) is not None for key in TOPICS[name]["keys"]
    )


def topic_of(text: str, snapshot: dict[str, Any] | None = None) -> str:
    """The topic a question is about, among those the connected platform tracks."""
    norm = normalize(text)
    tracked = [name for name in _ORDER if _tracks(snapshot, name)] or ["xatlov"]
    for name in tracked:
        if any(word in norm for word in TOPICS[name]["words"]):
            return name
    # A general question ("Qalay?") is about the platform's main work.
    return next((name for name in ("xatlov", "maktab") if name in tracked), tracked[0])


def _table(snapshot: dict[str, Any], needle: str) -> dict[str, Any] | None:
    for table in snapshot.get("tables") or []:
        if isinstance(table, dict) and needle in normalize(str(table.get("name") or "")):
            return table
    return None


def _rows_text(table: dict[str, Any], limit: int) -> list[str]:
    columns = table.get("columns") or []
    out = []
    for row in (table.get("rows") or [])[:limit]:
        label = row[0]
        cells = [
            f"{columns[i] if i < len(columns) else i}: "
            + (fmt(cell) if isinstance(cell, float | int) else str(cell))
            for i, cell in enumerate(row[1:], start=1)
        ]
        out.append(f"- {label}: " + "; ".join(cells))
    return out


def describe(snapshot: dict[str, Any], question: str, *, base_url: str = "") -> str:
    """Notes for the model: every indicator, plus the tables that fit the question."""
    lines = [
        f"Connected platform «{snapshot.get('title') or snapshot.get('source')}» "
        f"({snapshot.get('source')}); its numbers were computed at {snapshot.get('time')}.",
        "Indicators:",
    ]
    for item in snapshot.get("indicators") or []:
        lines.append(f"- {item['name']}: {_with_unit(item['value'], item['unit'])}")
    asked = _stems(question)
    tables = snapshot.get("tables") or []
    topic = TOPICS[topic_of(question, snapshot)]
    preferred = [t for t in tables if any(n in normalize(t["name"]) for n in topic["tables"])]
    related = [
        t
        for t in tables
        if t not in preferred and _stems(t["name"] + " " + " ".join(t["columns"])) & asked
    ]
    for table in (preferred + related)[:4]:
        lines.append(f"Table «{table['name']}» (first column is the label):")
        lines.extend(_rows_text(table, 15))
    pages = snapshot.get("pages") or {}
    if base_url and pages:
        lines.append(
            "Lists of people (names) are NOT in Hamroh; they open on the platform itself with the "
            "hokim's own login: " + ", ".join(f"{k}: {base_url}{v}" for k, v in pages.items())
        )
    return "\n".join(lines)[:9000]


def _facts(snapshot: dict[str, Any], topic: str) -> list[str]:
    def value(key: str) -> float | None:
        return indicator(snapshot, key)

    facts: list[str] = []
    if topic == "xatlov":
        coverage, done, base = (
            value("xatlov_qamrovi"),
            value("xatlovdan_otgan_xonadonlar"),
            value("baza_xonadonlar"),
        )
        if coverage is not None and done is not None and base:
            facts.append(
                f"xatlov qamrovi {fmt(coverage)}% ({fmt(base)} tadan {fmt(done)} ta xonadon)"
            )
        elif done is not None:
            facts.append(f"xatlovdan {fmt(done)} ta xonadon o‘tgan")
        if (idle := value("xatlov_boshlamagan_mahallalar")) is not None and idle > 0:
            facts.append(f"{fmt(idle)} ta mahalla xatlovni hali boshlamagan")
        if (week := value("hafta_xatlov")) is not None:
            facts.append(f"so‘nggi 7 kunda {fmt(week)} ta xonadon")
    elif topic == "joylashtirish":
        placed, found = value("joylashtirilganlar"), value("xatlovda_topilgan_ishsizlar")
        if placed is not None and found:
            facts.append(
                f"xatlovda topilgan {fmt(found)} ishsizdan {fmt(placed)} tasi ishga joylashgan"
            )
        if (week := value("hafta_joylashtirilgan")) is not None:
            facts.append(f"so‘nggi 7 kunda {fmt(week)} kishi")
    elif topic == "anketa":
        if (missing := value("anketasiz_ishsizlar")) is not None:
            facts.append(f"{fmt(missing)} nafar topilgan ishsizning anketasi to‘ldirilmagan")
        if (week := value("hafta_yangi_anketa")) is not None:
            facts.append(f"so‘nggi 7 kunda {fmt(week)} ta anketa")
    elif topic == "topshiriq" and (late := value("muddati_otgan_topshiriqlar")) is not None:
        facts.append(f"{fmt(late)} ta topshiriqning muddati o‘tgan")
    for key, sentence, only_positive in _SIMPLE.get(topic, ()):
        number = value(key)
        if number is not None and (number > 0 or not only_positive):
            facts.append(sentence.format(v=fmt(number)))
    table = None
    for needle in TOPICS[topic]["tables"]:
        table = _table(snapshot, needle)
        if table:
            break
    if table and topic in ("xatlov", "joylashtirish") and table["rows"]:
        worst = [
            f"{row[0]} ({fmt(row[1])}{'%' if topic == 'xatlov' else ''})"
            for row in table["rows"][:3]
            if len(row) > 1 and isinstance(row[1], float | int)
        ]
        if worst and topic == "xatlov":
            facts.append("eng orqada: " + ", ".join(worst))
    return facts


def letter_text(
    snapshot: dict[str, Any] | None,
    *,
    project_name: str,
    person_name: str,
    question: str,
    sender: str,
) -> str:
    """A short request letter ("so'rov xati") asking why the work is behind, with the
    platform's own numbers; fits one Telegram message and the 900-character limit."""
    topic = topic_of(question, snapshot)
    facts = _facts(snapshot or {}, topic)
    text = (
        f"Hurmatli {person_name}! «{project_name}» bo‘yicha {TOPICS[topic]['label']} sust ketmoqda"
    )
    text += (": " + "; ".join(facts) + ".") if facts else "."
    text += (
        " Ish nega ketmayotganini, sababini va ko‘rilayotgan choralarni bugun yozma ravishda "
        "ma’lum qiling."
    )
    return f"{text[:820]} — {sender}"


def base_url(url: str) -> str:
    parts = urlsplit(url)
    return f"{parts.scheme}://{parts.netloc}" if parts.scheme and parts.netloc else ""


def dated_snapshot(body: Any, old: dict[str, Any] | None, day: str) -> dict[str, Any]:
    """Keep one comparable previous day. Repeated syncs today never erase the baseline."""
    current = parse_snapshot(body)
    current["observed_on"] = day
    if old and old.get("source") == current["source"] and old.get("observed_on"):
        if old["observed_on"] < day:
            current["previous"] = {
                k: old.get(k) for k in ("observed_on", "time", "tables", "indicators")
            }
        elif old["observed_on"] == day and old.get("previous"):
            current["previous"] = old["previous"]
    return current


def reports_unemployment(snapshot: dict[str, Any] | None) -> bool:
    return any(
        re.search("ishsizlik|ишсизлик|безработиц|unemployment", str(column), re.I)
        for table in (snapshot or {}).get("tables", [])
        for column in table.get("columns", [])
    )


# Exact names in the web map catalogue (lib/geo/xatirchi-villages.json).
XATIRCHI_AREAS = frozenset(
    [
        "Mustaqillik",
        "Dehqonobod",
        "Sangijuman",
        "Bog'chakalon",
        "Istiqlol",
        "Farovon",
        "Changir",
        "Oltinobod",
        "Ko'ksaroy",
        "Ikrom karvon",
        "Chag'atoy",
        "Yangi qurilish",
        "Uchtepa",
        "Mirzo ulug'bek",
        "Saroy",
        "Kattasoy",
        "Samarqand",
        "Oq oltin",
        "Xo'jaqo'rg'on",
        "Avoqli",
        "Oltinsoy",
        "Do'stlik",
        "Alisher navoiy",
        "Qo'rg'ontepa",
        "Jaloyir",
        "Yangi",
        "Olmazor",
        "Qoracha",
        "Uyshun",
        "Chinobod",
        "Oqtepa",
        "Bunyodkor",
        "Xo'jaqulobod",
        "Mirishkor",
        "Zarbdor",
        "Paraxun",
        "Damariq",
        "Langar",
        "Baxshijar",
        "Nayman",
        "Toshquloq",
        "Navbahor",
        "Miyonqol",
        "Bog'ishamol",
        "Qo'shchinor",
        "Koriz arab",
        "Paxtakor",
        "Zarafshon",
        "Galabek",
        "Novja",
        "Angidon",
        "Tinchlik",
        "Binokor",
        "Tamabaxrin",
        "Amir temur",
        "Fidokor",
        "Bug'irdoq",
        "Navro'z",
        "Guliston",
        "Qo'rg'oncha",
        "Tasmachi",
        "Quchchi",
        "Chechakota",
        "Madaniyat",
        "Maydon",
        "Mirdosh",
        "Uchqora",
        "Xonaqa",
        "Polvon ota",
    ]
)
