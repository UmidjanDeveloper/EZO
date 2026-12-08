"""Live weather from MET Norway or Open-Meteo (free, no key): "Bugun ob-havo qanday?",
"Ertaga Samarqandda yomg'ir yog'adimi?", "Погода в Навои на неделю".

Optimus reads the numbers for the place in the question (Uzbekistan's cities and district centres
are built in; other places go through the geocoding adapters) or for EZO_WEATHER_PLACE, and the
model answers from those numbers only. Nothing is guessed when no source answers. Which source
is used is decided by `ezo_api.apis` (MET Norway first, then Open-Meteo, as policy allows).
"""

from __future__ import annotations

import asyncio
import re
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import date, datetime
from typing import TYPE_CHECKING, Any
from zoneinfo import ZoneInfo

from ezo_api.core.text import normalize

if TYPE_CHECKING:
    from ezo_api.apis.core import ApiResult

FORECAST_DAYS = 7
MAX_PLACES = 3

_WEATHER = re.compile(
    r"(\bob[- ]?i?[- ]?havo|\bhavo (qanday|qanaqa|harorati|necha|sovuq|issiq|ochiq|bulut|"
    r"yaxshi|yomon|o'zgar)|\bhavo harorat|\bharorat (qanday|necha)|\bnechchi? gradus|"
    r"\bgradus (bor|bo'ladi|sovuq|issiq)|\byomg'ir (yog'|bo'ladimi|bo'ladi)|"
    r"\bqor (yog'|bo'ladimi|bo'ladi)|\bweather\b|\bforecast\b|\bhow (hot|cold|warm) is it|"
    r"\bis it (raining|snowing)|\bwill it (rain|snow)|\bпогод|\bсколько градус|"
    r"\bбудет ли (дождь|снег)|\bтемпература (на улице|сегодня|завтра|в )|"
    r"\bоб[- ]?ҳаво|\bҳаво (қандай|ҳарорати|қанақа)|\bёмғир ёғ|\bқор ёғ)"
)


def wants_weather(text: str) -> bool:
    return bool(_WEATHER.search(normalize(text)))


@dataclass(frozen=True, slots=True)
class Place:
    name: str
    latitude: float
    longitude: float
    country: str = "O'zbekiston"


# Regional centres and the cities people ask about most; district centres of Navoiy region
# because the hokimiyat works there. Aliases are word starts, so suffixes (-da, -ning, -ga)
# still match: "Samarqandda", "Toshkentning", "в Навои".
_GAZETTEER: tuple[tuple[Place, tuple[str, ...]], ...] = (
    (
        Place("Xatirchi", 40.07, 65.97),
        (
            "xatirchi",
            "hatirchi",
            "khatirchi",
            "khatyrchi",
            "yangirabot",
            "хатирчи",
            "хатырчи",
            "янгиработ",
        ),
    ),
    (Place("Karmana", 40.1333, 65.3667), ("karmana", "кармана")),
    (Place("Nurota", 40.5614, 65.6886), ("nurota", "nurata", "нурота", "нурата")),
    (Place("Zarafshon", 41.5667, 64.2), ("zarafshon", "zarafshan", "зарафшон", "зарафшан")),
    (Place("Uchquduq", 42.1567, 63.5522), ("uchquduq", "uchkuduk", "учқудуқ", "учкудук")),
    (Place("Navoiy", 40.1039, 65.3739), ("navoiy", "navoi", "навоий", "навои")),
    (Place("Toshkent", 41.3111, 69.2797), ("toshkent", "tashkent", "тошкент", "ташкент")),
    (Place("Chirchiq", 41.4689, 69.5822), ("chirchiq", "chirchik", "чирчиқ", "чирчик")),
    (Place("Angren", 41.0167, 70.1436), ("angren", "ангрен")),
    (Place("Olmaliq", 40.8447, 69.5983), ("olmaliq", "almalyk", "олмалиқ", "алмалык")),
    (Place("Samarqand", 39.6542, 66.9597), ("samarqand", "samarkand", "самарқанд", "самарканд")),
    (
        Place("Kattaqo'rg'on", 39.8989, 66.2561),
        ("kattaqo'rg'on", "kattakurgan", "каттақўрғон", "каттакурган"),
    ),
    (Place("Buxoro", 39.7681, 64.4556), ("buxoro", "bukhara", "бухоро", "бухара")),
    (Place("Qarshi", 38.8606, 65.7891), ("qarshi", "karshi", "қарши", "карши")),
    (Place("Shahrisabz", 39.0578, 66.8342), ("shahrisabz", "шаҳрисабз", "шахрисабз")),
    (Place("Termiz", 37.2242, 67.2783), ("termiz", "termez", "термиз", "термез")),
    (Place("Jizzax", 40.1158, 67.8422), ("jizzax", "jizzakh", "жиззах", "джизак")),
    (Place("Guliston", 40.4897, 68.7842), ("guliston", "gulistan", "гулистон", "гулистан")),
    (Place("Andijon", 40.7821, 72.3442), ("andijon", "andijan", "андижон", "андижан")),
    (Place("Farg'ona", 40.3864, 71.7864), ("farg'ona", "fergana", "фарғона", "фергана")),
    (Place("Qo'qon", 40.5286, 70.9425), ("qo'qon", "kokand", "қўқон", "коканд")),
    (Place("Namangan", 40.9983, 71.6726), ("namangan", "наманган")),
    (Place("Urganch", 41.55, 60.6333), ("urganch", "urgench", "урганч", "ургенч")),
    (Place("Xiva", 41.3783, 60.3639), ("xiva", "khiva", "хива")),
    (Place("Nukus", 42.4531, 59.6103), ("nukus", "нукус")),
)
_ALIASES = re.compile(
    "|".join(
        f"(?P<p{i}>(?<!\\w)(?:{'|'.join(re.escape(a) for a in aliases)}))"
        for i, (_, aliases) in enumerate(_GAZETTEER)
    )
)

# Capitalised words that are not places ("Salom Optimus, Bugun ...").
_NOT_PLACES = frozenset(
    "ezo optimus hamroh salom assalomu bugun ertaga indinga hozir menga bizga qanday qanaqa "
    "nima necha "
    "iltimos ayt aytib hafta haftalik ob-havo obi havo what weather today tomorrow is will "
    "the please hello hi погода сегодня завтра какая какой скажи привет здравствуйте "
    "dushanba seshanba chorshanba payshanba juma shanba yakshanba "
    # question and command words that open a sentence ("Where is Bukhara?")
    "where who which how when why what find show tell give locate qayerda qayer qayerga "
    "qaysi qachon kim qancha qani top toping ko'rsat где как кто когда какой какая куда "
    "откуда найди покажи сколько қаерда қаер қайси қачон ким".split()
)
# Uzbek -ta / -ka / -qa follow only a matching consonant ("Toshkentta", "Buxorokka" is not a
# word): "Nurota" keeps its "ta".
_SUFFIX_AFTER = {"ta": "ptkfsxhqcş", "ka": "k", "qa": "q"}
_SUFFIX = re.compile(r"(dagi|ning|da|ta|ga|ka|qa|ni|dan|tan|де|да|га|ни|нинг|дан|е|у|а)$")
_CAPITALISED = re.compile(r"(?<![\w'])([A-ZА-ЯЁЎҚҒҲ][\w'‘’ʻ-]{2,})")


def places_in(text: str) -> list[Place]:
    """Built-in places named in the text, in order of first mention (at most MAX_PLACES)."""
    found: list[Place] = []
    for match in _ALIASES.finditer(normalize(text)):
        index = int(next(k for k, v in match.groupdict().items() if v)[1:])
        place = _GAZETTEER[index][0]
        if place not in found:
            found.append(place)
    return found[:MAX_PLACES]


def place_candidates(text: str) -> list[str]:
    """Capitalised words that may name a place Optimus does not know ("Moskvada" → "Moskva")."""
    names: list[str] = []
    for word in _CAPITALISED.findall(text):
        word = word.strip("'‘’ʻ-")
        clean = normalize(word)
        if clean in _NOT_PLACES:
            continue
        stem = _SUFFIX.sub("", clean) if len(clean) > 5 else clean
        suffix = clean[len(stem) :]
        if suffix in _SUFFIX_AFTER and stem[-1:] not in _SUFFIX_AFTER[suffix]:
            stem = clean
        for name in (word[: len(stem)] if len(clean) == len(word) else stem, word):
            if len(name) >= 3 and name not in names:
                names.append(name)
    return names[:4]


def default_place(setting: str) -> Place:
    """EZO_WEATHER_PLACE: a built-in place name ("Xatirchi") or "lat,lon[,name]"."""
    raw = (setting or "").strip()
    named = places_in(raw)
    if named:
        return named[0]
    parts = [p.strip() for p in raw.split(",")]
    if len(parts) >= 2:
        try:
            lat, lon = float(parts[0]), float(parts[1])
        except ValueError:
            pass
        else:
            if -90 <= lat <= 90 and -180 <= lon <= 180:
                return Place(parts[2] if len(parts) > 2 and parts[2] else f"{lat}, {lon}", lat, lon)
    return _GAZETTEER[6][0]  # Toshkent


# ------------------------------------------------------------------------------ days

_UZ_WEEKDAYS = ("dushanba", "seshanba", "chorshanba", "payshanba", "juma", "shanba", "yakshanba")
_WEEKDAY_WORDS: tuple[tuple[str, ...], ...] = (
    ("dushanba", "monday", "понедельник", "душанба"),
    ("seshanba", "tuesday", "вторник", "сешанба"),
    ("chorshanba", "wednesday", "сред", "чоршанба"),
    ("payshanba", "thursday", "четверг", "пайшанба"),
    ("juma", "friday", "пятниц", "жума"),
    ("shanba", "saturday", "суббот", "шанба"),
    ("yakshanba", "sunday", "воскресен", "якшанба"),
)
_TOMORROW = re.compile(r"\b(ertaga|ertangi|tomorrow|завтра|эртага)")
_AFTER = re.compile(r"\b(indinga|indin|day after tomorrow|послезавтра|индинга)")
_WEEK = re.compile(r"\b(hafta|week|недел|ҳафта|7 kun|yetti kun)")


def requested_days(text: str, today: date) -> list[int]:
    """Day offsets (0 = today) the question asks about; today is always included."""
    norm = normalize(text)
    if _WEEK.search(norm):
        return list(range(FORECAST_DAYS))
    days = {0}
    if _AFTER.search(norm):
        days.add(2)
    elif _TOMORROW.search(norm):
        days.add(1)
    for weekday, words in enumerate(_WEEKDAY_WORDS):
        if any(re.search(rf"(?<!\w){re.escape(w)}", norm) for w in words):
            days.add((weekday - today.weekday()) % 7)
    if days == {0}:
        days.add(1)  # "Ob-havo qanday?": today and what comes next
    return sorted(days)


# ------------------------------------------------------------------------------ codes

_CODES: dict[int, str] = {
    0: "ochiq osmon",
    1: "asosan ochiq",
    2: "qisman bulutli",
    3: "bulutli",
    45: "tuman",
    48: "qirovli tuman",
    51: "kuchsiz shivalama yomg'ir",
    53: "shivalama yomg'ir",
    55: "kuchli shivalama yomg'ir",
    56: "muzlovchi shivalama yomg'ir",
    57: "kuchli muzlovchi shivalama yomg'ir",
    61: "kuchsiz yomg'ir",
    63: "yomg'ir",
    65: "kuchli yomg'ir",
    66: "muzlovchi yomg'ir",
    67: "kuchli muzlovchi yomg'ir",
    71: "kuchsiz qor",
    73: "qor",
    75: "kuchli qor",
    77: "qor donachalari",
    80: "kuchsiz jala",
    81: "jala",
    82: "kuchli jala",
    85: "qor yog'ishi",
    86: "kuchli qor yog'ishi",
    95: "momaqaldiroq",
    96: "do'l bilan momaqaldiroq",
    99: "kuchli do'l bilan momaqaldiroq",
}


def condition(code: Any) -> str:
    """WMO code (Open-Meteo) or MET Norway symbol ("lightrain_showers_day") in Uzbek."""
    if isinstance(code, str) and code and not code.isdigit():
        from ezo_api.apis.catalog import met_condition

        return met_condition(code)
    try:
        return _CODES.get(int(code), f"WMO kodi {int(code)}")
    except (TypeError, ValueError):
        return "noma'lum"


# ------------------------------------------------------------------------------ chain

Chain = Callable[[list[tuple[str, dict[str, Any]]]], Awaitable["ApiResult"]]
"""Runs a fallback chain of data adapters (Optimus's tool registry) and returns the first answer,
the last failure, or a POLICY_DISABLED result naming why no adapter is enabled."""

FORECAST_CHAIN = ("weather_met", "weather_open_meteo")
GEOCODE_CHAIN = ("geocode", "geocode_open_meteo", "geonames")
_PAST = re.compile(r"\b(20\d\d|19\d\d)-(\d\d)-(\d\d)\b|\b(\d\d)\.(\d\d)\.(\d{4})\b")


def past_day(text: str, today: date) -> date | None:
    """A past date in a weather question ("2025-01-10 da havo qanday edi?")."""
    match = _PAST.search(text)
    if not match:
        return None
    try:
        day = (
            date(int(match.group(1)), int(match.group(2)), int(match.group(3)))
            if match.group(1)
            else date(int(match.group(6)), int(match.group(5)), int(match.group(4)))
        )
    except ValueError:
        return None
    return day if day < today else None


async def geocode(chain: Chain, name: str) -> Place | None:
    result = await chain([(n, {"q": name, "limit": 1}) for n in GEOCODE_CHAIN])
    if not result.ok or not (result.data or {}).get("places"):
        return None
    top = result.data["places"][0]
    try:
        return Place(str(top.get("name") or name), float(top["lat"]), float(top["lon"]),
                     str(top.get("country") or ""))  # fmt: skip
    except (KeyError, TypeError, ValueError):
        return None


# ------------------------------------------------------------------------------ describe


def _num(value: Any, unit: str = "", digits: int = 1) -> str:
    if value is None:
        return "?"
    try:
        number = round(float(value), digits)
    except (TypeError, ValueError):
        return "?"
    if number == 0:
        number = 0.0  # no "-0.0"
    text = f"{number:.{digits}f}".rstrip("0").rstrip(".") if digits else f"{number:.0f}"
    return f"{text}{unit}"


def _at(values: Any, index: int) -> Any:
    return values[index] if isinstance(values, list) and 0 <= index < len(values) else None


def _parts(*pieces: tuple[str, str]) -> str:
    return ", ".join(f"{label}{value}" for label, value in pieces if value and "?" not in value)


def describe(place: Place, body: dict[str, Any], days: list[int]) -> str:
    """Facts for the model: current conditions and the requested days."""
    current = body.get("current") or {}
    daily = body.get("daily") or {}
    zone = str(body.get("timezone") or "GMT")
    source = str(body.get("source") or "Open-Meteo")
    where = f"{place.name}" + (f", {place.country}" if place.country else "")
    feels = _num(current.get("apparent_temperature"), "°C")
    lines = [
        f"LIVE WEATHER from {source} for {where} ({place.latitude:.2f}, {place.longitude:.2f}); "
        f"values at {str(current.get('time') or '?').replace('T', ' ')} {zone} time.",
        "Now: "
        + _parts(
            ("", _num(current.get("temperature_2m"), "°C")
             + (f" (feels like {feels})" if "?" not in feels else "")),
            ("", condition(current.get("weather_code"))),
            ("wind ", _num(current.get("wind_speed_10m"), " km/h")),
            ("humidity ", _num(current.get("relative_humidity_2m"), "%", 0)),
            ("precipitation ", _num(current.get("precipitation"), " mm")),
        )
        + ".",
    ]  # fmt: skip
    dates = daily.get("time") or []
    labels = {0: "bugun", 1: "ertaga", 2: "indinga"}
    for offset in days:
        day = _at(dates, offset)
        if day is None:
            continue
        try:
            weekday = _UZ_WEEKDAYS[date.fromisoformat(str(day)).weekday()]
        except ValueError:
            weekday = ""
        label = ", ".join(x for x in (labels.get(offset, ""), weekday) if x)
        lines.append(
            f"{day} ({label}): "
            + _parts(
                ("", f"{_num(_at(daily.get('temperature_2m_min'), offset), '°C')} … "
                     f"{_num(_at(daily.get('temperature_2m_max'), offset), '°C')}"),
                ("", condition(_at(daily.get("weather_code"), offset))),
                ("chance of precipitation ",
                 _num(_at(daily.get("precipitation_probability_max"), offset), "%", 0)),
                ("precipitation ", _num(_at(daily.get("precipitation_sum"), offset), " mm")),
                ("wind up to ", _num(_at(daily.get("wind_speed_10m_max"), offset), " km/h")),
            )
            + "."
        )  # fmt: skip
    return "\n".join(lines)


def describe_archive(place: Place, daily: dict[str, Any]) -> str:
    lines = [f"PAST WEATHER (Open-Meteo archive, modelled) for {place.name}:"]
    for i, day in enumerate(daily.get("time") or []):
        lines.append(
            f"{day}: {_num(_at(daily.get('temperature_2m_min'), i), '°C')} … "
            f"{_num(_at(daily.get('temperature_2m_max'), i), '°C')}, precipitation "
            f"{_num(_at(daily.get('precipitation_sum'), i), ' mm')}."
        )
    return "\n".join(lines)


ANSWER_RULES = (
    "Answer the weather question from these numbers only, in the user's language; name the "
    "place and the day. Never invent values that are not listed. These are weather-model "
    "forecasts (not observations and not an official Uzhydromet bulletin); say so only if "
    "asked how reliable they are. Credit the source named above."
)


@dataclass(slots=True)
class WeatherReport:
    notes: list[str]
    places: list[Place]
    failed: list[str]
    source_name: str = ""
    """Provider of the numbers ("MET Norway", "Open-Meteo"); empty when nothing was read."""
    source_url: str = ""


async def report(
    chain: Chain, text: str, *, default: Place, timezone: str, now: datetime | None = None
) -> WeatherReport:
    """Read the live weather for the places in the question (or the default place)."""
    today = (now or datetime.now(ZoneInfo(timezone))).date()
    days = requested_days(text, today)
    past = past_day(text, today)
    places = places_in(text)
    unknown_note = ""
    if not places:
        asked = place_candidates(text)
        for name in asked:
            found = await geocode(chain, name)
            if found is not None:
                places = [found]
                break
        else:
            if asked:
                unknown_note = (
                    f"Optimus could not find the place «{asked[0]}»; the numbers below are for "
                    f"{default.name}. Say so and ask the user to name a nearby city."
                )
    places = places or [default]

    async def one(place: Place) -> tuple[str, ApiResult] | ApiResult:
        local = place.country in ("O'zbekiston", "Oʻzbekiston", "Uzbekistan", "Узбекистан")
        zone = timezone if local else "auto"
        point = {"lat": place.latitude, "lon": place.longitude}
        if past is not None:
            result = await chain(
                [("weather_archive", {**point, "start": past.isoformat(), "end": past.isoformat(),
                                      "timezone": timezone if local else "UTC"})]
            )  # fmt: skip
            return (describe_archive(place, result.data["daily"]), result) if result.ok else result
        result = await chain(
            [(name, {**point, "timezone": zone if name != "weather_met" else timezone,
                     "days": FORECAST_DAYS}) for name in FORECAST_CHAIN]
        )  # fmt: skip
        return (describe(place, result.data, days), result) if result.ok else result

    results = await asyncio.gather(*(one(p) for p in places))
    notes: list[str] = [unknown_note] if unknown_note else []
    failed: list[str] = []
    source_name = source_url = ""
    for place, result in zip(places, results, strict=True):
        if isinstance(result, tuple):
            notes.append(result[0])
            data = result[1].data or {}
            source_name = source_name or str(data.get("source") or result[1].provider)
            source_url = source_url or result[1].source_url
            continue
        failed.append(place.name)
        if result.error_code == "POLICY_DISABLED" or result.error_code == "AUTH_REQUIRED":
            notes.append(
                f"No live weather source is switched on in this Optimus installation "
                f"({result.error_message}). Tell the user the weather cannot be read until the "
                "owner configures it; do NOT guess or estimate any numbers."
            )
        else:
            notes.append(
                f"Optimus tried to read the live weather for {place.name}, but it failed: "
                f"{result.error_message} Say the live weather could not be read right now; do "
                "NOT guess or estimate any numbers."
            )
    if len(failed) < len(places):
        notes.append(ANSWER_RULES)
    return WeatherReport(notes, places, failed, source_name, source_url)
