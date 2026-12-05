"""Which data sources a question needs, with the arguments for each (fallback chains first
to last). Plain rules over the normalized text (uz Latin/Cyrillic, ru, en), so every choice
is explainable; at most MAX_NEEDS sources are read per question, never the whole catalog."""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date
from decimal import Decimal, InvalidOperation
from typing import Any

from ezo_api.core.text import normalize
from ezo_api.weather import Place, place_candidates, places_in

MAX_NEEDS = 3

Call = tuple[str, dict[str, Any]]


@dataclass(frozen=True, slots=True)
class Need:
    topic: str
    calls: tuple[Call, ...]
    note: str = ""
    """Something the model should know about how the arguments were chosen."""


# ----------------------------------------------------------------------------- triggers

_CURRENCIES: tuple[tuple[str, str], ...] = (
    ("USD", r"dollar|usd|доллар|dollor"),
    ("EUR", r"evro|euro|eur\b|евро|yevro"),
    ("RUB", r"rubl|rub\b|рубл"),
    ("GBP", r"funt|gbp|фунт|pound"),
    ("CNY", r"yuan|cny|юан"),
    ("KZT", r"tenge|kzt|тенге"),
    ("TRY", r"\blira|try\b|лир[аы]"),
    ("JPY", r"\byen\b|jpy|иен"),
    ("KRW", r"\bvon\b|krw|вон[аы]?\b"),
    ("CHF", r"frank|chf|франк"),
    ("AED", r"dirham|aed|дирхам"),
)
_CURRENCY_WORDS = re.compile(
    r"(?<!\w)(" + "|".join(p for _, p in _CURRENCIES) + r")|\bvalyuta|\bвалют|\bexchange rate|"
    r"\bcurrenc|\bкурс валют"
)
_SUM = re.compile(r"\bso'm|\bсўм|\bсум\b|\bсумм?ах?\b|\buzs\b|\bsom\b")
_AIR = re.compile(
    r"havo sifati|havo ifloslan|\bifloslanish|\baqi\b|pm ?2[.,]?5|\bpm ?10\b|air quality|"
    r"air pollution|качеств\w* воздух|загрязнен\w* воздух|\bсмог|\bsmog|ҳаво сифати"
)
_QUAKE = re.compile(r"zilzila|yer silkin|earthquake|seism|землетряс|сейсм|зилзила|ер силкин")
_NATURAL = re.compile(
    r"tabiiy ofat|o'rmon yong'in|\bvulqon|\btoshqin|natural (event|disaster)|wildfire|volcano|"
    r"стихийн|лесн\w* пожар|вулкан|наводнен|табиий офат"
)
_SOLAR = re.compile(
    r"quyosh (radiatsiya|energiya|nurlanish|panel)|insolyatsiya|solar (radiation|energy|panel)|"
    r"солнечн\w* (радиац|энерг|панел)|инсоляц|қуёш (радиация|энергия)"
)
_INDICATORS: tuple[tuple[str, str], ...] = (
    ("NY.GDP.PCAP.CD", r"aholi jon boshiga|per capita|на душу"),
    ("NY.GDP.MKTP.CD", r"yalpi ichki mahsulot|\byaim\b|\bgdp\b|\bввп\b|валов\w* внутрен|\bялм\b"),
    ("FP.CPI.TOTL.ZG", r"inflyatsiya|inflation|инфляц|инфляция"),
    ("SL.UEM.TOTL.ZS", r"ishsizlik darajasi|unemployment rate|уровень безработ"),
    ("SP.POP.TOTL", r"\baholi(si|sining)?\b|population|население|населения|\bаҳоли"),
)
_COUNTRIES: tuple[tuple[str, str], ...] = (
    ("KAZ", r"qozog'iston|kazakhstan|казахстан|қозоғистон"),
    ("KGZ", r"qirg'iziston|kyrgyz|кыргыз|киргиз|қирғизистон"),
    ("TJK", r"tojikiston|tajikistan|таджикистан|тожикистон"),
    ("TKM", r"turkmaniston|turkmenistan|туркменистан|туркманистон"),
    ("AFG", r"afg'oniston|afghanistan|афганистан"),
    ("RUS", r"rossiya|russia|росси"),
    ("CHN", r"xitoy|china|китай|хитой"),
    ("USA", r"\baqsh|united states|\busa\b|\bсша\b"),
    ("TUR", r"turkiya|turkey|türkiye|турци"),
    ("IND", r"hindiston|india\b|инди[яи]"),
    ("DEU", r"germaniya|germany|германи"),
    ("UZB", r"o'zbekiston|uzbekistan|узбекистан|ўзбекистон"),
)
_TRADE = re.compile(
    r"\beksport|\bexport|\bэкспорт|\bimport\b|\bimportі?|\bимпорт|tashqi savdo|foreign trade|"
    r"внешн\w* торгов"
)
_IMPORT = re.compile(r"\bimport|\bимпорт")
_PAPERS = re.compile(
    r"ilmiy maqola|\bmaqolalar|ilmiy ish|scientific (paper|article)|research paper|"
    r"\bpapers? (on|about)|научн\w* стат|\bстатьи (о|об|про)|\barxiv|\bpreprint|ilmiy manba"
)
_BOOKS = re.compile(r"\bkitob(lar|larni|ni)?\b|\bbooks? (about|on|by)|\bкниг[иау]?\b|\bкитоб")
_WIKI = re.compile(r"vikipediya|wikipedia|википеди|wikidata|\bkim (edi|bo'lgan)\b")
_FOOD = re.compile(r"mahsulot|tarkib|shtrix|barcode|product|продукт|состав|штрих")
_BARCODE = re.compile(r"(?<!\d)(\d{8,14})(?!\d)")
_GITHUB = re.compile(r"\bgithub")
_GITHUB_FIND = re.compile(
    r"repo(lar|zitoriy|sitor|s\b)|mashhur|popular|eng ko'p yulduz|most starred"
)
"""A search for public repositories, not work on the user's own project ("bugni top")."""
_GEOCODE = re.compile(r"koordinat|qayerda joylashgan|where is|где находится|координат")
_NEAR = re.compile(r"\byaqin|\batrof|nearby|\bnear\b|рядом|ближайш|яқин")
_AMENITIES: tuple[tuple[str, str], ...] = (
    ("hospital", r"shifoxona|kasalxona|hospital|больниц|шифохона|касалхона"),
    ("clinic", r"poliklinika|klinika|clinic|поликлиник|клиник"),
    ("pharmacy", r"dorixona|apteka|pharmac|аптек|дорихона"),
    ("school", r"\bmaktab|\bschool|\bшкол|\bмактаб"),
    ("kindergarten", r"bog'cha|kindergarten|детск\w* сад|боғча"),
    ("bank", r"\bbank|\bбанк"),
    ("restaurant", r"restoran|restaurant|ресторан"),
    ("cafe", r"\bkafe|\bcafe|\bкафе"),
    ("fuel", r"zapravka|yoqilg'i|benzin|fuel|заправк|\bазс"),
    ("police", r"politsiya|militsiya|police|полиц"),
    ("place_of_worship", r"masjid|mosque|мечет|масжид"),
    ("marketplace", r"\bbozor|\bmarket\b|рынок|базар"),
    ("post_office", r"pochta|post office|почт"),
)
_ROUTE = re.compile(
    r"masofa|necha km|qancha km|necha kilometr|\byo'l\b|distance|\broute\b|how far|расстоян|"
    r"маршрут|сколько км|масофа"
)
_FLIGHTS = re.compile(r"samolyot|\breys(lar)?\b|flights?\b|aircraft|самол[её]т|\bрейс|aviatsiya")
_FLIGHTS_NOW = re.compile(r"osmon|ustida|hozir|\bover\b|\bnow\b|\bнад\b|сейчас|ҳозир")
_TIME = re.compile(
    r"soat necha|vaqt necha|hozir soat|what time|time zone|vaqt zonasi|soat mintaqasi|"
    r"который час|сколько времени|часов\w* пояс|соат неча"
)
_NEWS = re.compile(r"\byangilik|\bnews\b|\bновост|\bянгилик")
_ZONES: tuple[tuple[str, str], ...] = (
    ("Europe/Moscow", r"moskva|moscow|москв"),
    ("Europe/London", r"london|лондон"),
    ("America/New_York", r"nyu[- ]?york|new york|нью[- ]?йорк"),
    ("Asia/Dubai", r"dubay|dubai|дуба[йи]"),
    ("Europe/Istanbul", r"istanbul|стамбул|истанбул"),
    ("Asia/Shanghai", r"pekin|beijing|пекин|shanxay|shanghai|шанха"),
    ("Asia/Tokyo", r"tokio|tokyo|токио"),
    ("Asia/Seoul", r"seul|seoul|сеул"),
    ("Europe/Berlin", r"berlin|берлин"),
    ("Europe/Paris", r"parij|paris|париж"),
    ("Asia/Almaty", r"olmaota|almaty|алмат"),
    ("Asia/Bishkek", r"bishkek|бишкек"),
    ("Asia/Dushanbe", r"\bdushanbe\b|душанбе"),
    ("Asia/Ashgabat", r"ashxobod|ashgabat|ашхабад"),
)
_ISO_DATE = re.compile(r"\b(20\d\d|19\d\d)-(\d\d)-(\d\d)\b|\b(\d\d)\.(\d\d)\.(\d{4})\b")
_NUMBER = re.compile(
    r"(?<![\w.])(\d{1,3}(?:[  ]\d{3})+|\d+(?:[.,]\d+)?)\s*(ming|mln|million|млн|тыс\w*)?"
)

_STOP = set(
    """haqida haqidagi bo'yicha top toping topib topgin ber bering menga bizga qidir qidirib
    ko'rsat ko'rsating ayt aytib nima nimalar qanday qanaqa eng so'nggi oxirgi yangi ilmiy
    maqola maqolalar maqolani kitob kitoblar kitobni kitoblarni iltimos ezo va bilan uchun
    about on find search show me latest recent new papers paper articles article books book
    please the a an of for in and some найди покажи о об про статьи статью книги книгу
    научные новые последние пожалуйста и в по на мне ҳақида топ бер ilmiy manba manbalar
    github da qidiring repolar repos repositories wikipedia vikipediya wikidata kim edi
    bo'lgan yangiliklar yangilik news новости янгиликлар bugungi""".split()
)


def _first_date(text: str) -> date | None:
    match = _ISO_DATE.search(text)
    if not match:
        return None
    try:
        if match.group(1):
            return date(int(match.group(1)), int(match.group(2)), int(match.group(3)))
        return date(int(match.group(6)), int(match.group(5)), int(match.group(4)))
    except ValueError:
        return None


def _amount(norm: str) -> Decimal | None:
    for match in _NUMBER.finditer(_ISO_DATE.sub(" ", norm)):
        raw = re.sub(r"[  ]", "", match.group(1)).replace(",", ".")
        try:
            value = Decimal(raw)
        except InvalidOperation:
            continue
        scale = match.group(2) or ""
        if scale == "ming" or scale.startswith("тыс"):
            value *= 1000
        elif scale in ("mln", "million", "млн"):
            value *= 1_000_000
        return value
    return None


def topic(text: str) -> str:
    """The subject words of a search request ("Sun'iy intellekt haqida ilmiy maqolalar top"
    → "sun'iy intellekt")."""
    words = [w.strip('?!.,:;«»"()') for w in normalize(text).split()]
    kept = [w for w in words if w and w not in _STOP and not w.isdigit()]
    return " ".join(kept[:8]).strip()


def _currencies(norm: str) -> list[str]:
    found: list[tuple[int, str]] = []
    for code, pattern in _CURRENCIES:
        match = re.search(rf"(?<!\w)({pattern})", norm)
        if match:
            found.append((match.start(), code))
    return [code for _, code in sorted(found)]


def _country(norm: str) -> str | None:
    for code, pattern in _COUNTRIES:
        if re.search(pattern, norm):
            return code
    return None


def _zone(norm: str, places: list[Place]) -> str:
    for zone, pattern in _ZONES:
        if re.search(pattern, norm):
            return zone
    return "Asia/Tashkent"


def live_needs(
    text: str, *, default: Place, today: date, enabled: Callable[[str], bool]
) -> list[Need]:
    """The needs of `plan` that at least one enabled adapter can answer."""
    return [
        need
        for need in plan(text, default=default, today=today)
        if any(enabled(name) for name, _ in need.calls)
    ]


def plan(text: str, *, default: Place, today: date) -> list[Need]:
    norm = normalize(text)
    places = places_in(text)
    here = places[0] if places else default
    point = {"lat": here.latitude, "lon": here.longitude}
    needs: list[Need] = []

    if _CURRENCY_WORDS.search(norm):
        codes = _currencies(norm)
        amount = _amount(norm)
        day = _first_date(text)
        if len(codes) >= 2 and not _SUM.search(norm):
            needs.append(
                Need("currency", (("fx_global", {"base": codes[0], "symbols": codes[1:],
                                                 "amount": str(amount or 1)}),))
            )  # fmt: skip
        elif day is not None and day < today:
            needs.append(
                Need("currency", (("cbu_history", {"code": (codes or ["USD"])[0],
                                                   "day": day.isoformat(),
                                                   "amount": str(amount) if amount else None}),))
            )  # fmt: skip
        else:
            needs.append(
                Need("currency", (("cbu_rates", {"codes": codes,
                                                 "amount": str(amount) if amount else None}),))
            )  # fmt: skip

    if _AIR.search(norm):
        needs.append(
            Need("air_quality", (("air_quality_openaq", point), ("air_quality_open_meteo", point)),
                 note=f"Air quality for {here.name}.")
        )  # fmt: skip

    if _QUAKE.search(norm):
        days = (
            2
            if re.search(r"\bbugun|\btoday|сегодня|бугун", norm)
            else (7 if re.search(r"hafta|week|недел|ҳафта", norm) else 30)
        )
        needs.append(
            Need("earthquakes", (("earthquakes", {**point, "radius_km": 500, "days": days,
                                                  "limit": 10}),),
                 note=f"Within 500 km of {here.name}, last {days} days.")
        )  # fmt: skip

    if _NATURAL.search(norm):
        needs.append(Need("natural_events", (("natural_events", {}),)))

    if _SOLAR.search(norm):
        needs.append(Need("solar", (("solar_climate", point),), note=f"For {here.name}."))

    for indicator, pattern in _INDICATORS:
        if re.search(pattern, norm):
            country = _country(norm)
            if country is None and places and not re.search(r"o'zbekiston|узбекистан", norm):
                break  # "Xatirchi aholisi": a district, not a country statistic
            needs.append(
                Need("statistics", (("worldbank", {"country": country or "UZB",
                                                   "indicator": indicator}),),
                     note="Country-level World Bank indicator.")
            )  # fmt: skip
            break

    if _TRADE.search(norm) and not _CURRENCY_WORDS.search(norm):
        flow = "M" if _IMPORT.search(norm) else "X"
        needs.append(
            Need("trade", (("trade", {"flow": flow, "year": today.year - 1}),
                           ("trade", {"flow": flow, "year": today.year - 2})),
                 note="Uzbekistan's total with the world (UN Comtrade).")
        )  # fmt: skip

    subject = topic(text)
    if _PAPERS.search(norm) and len(subject) >= 3:
        query = {"q": subject, "limit": 5}
        needs.append(
            Need("papers", (("papers_openalex", query), ("papers_crossref", query),
                            ("papers_arxiv", query)))
        )  # fmt: skip
    elif _BOOKS.search(norm) and len(subject) >= 3:
        needs.append(Need("books", (("books", {"q": subject, "limit": 5}),)))

    if _WIKI.search(norm) and len(subject) >= 2:
        needs.append(
            Need("encyclopedia", (("wikipedia_search", {"q": subject, "lang": "uz", "limit": 3}),
                                  ("wikipedia_search", {"q": subject, "lang": "en", "limit": 3}),
                                  ("wikidata_search", {"q": subject, "limit": 3})))
        )  # fmt: skip

    barcode = _BARCODE.search(norm)
    if barcode and _FOOD.search(norm):
        needs.append(Need("food_product", (("food_product", {"code": barcode.group(1)}),)))

    if _GITHUB.search(norm) and _GITHUB_FIND.search(norm) and len(subject) >= 2:
        needs.append(Need("github", (("github_search", {"q": subject, "limit": 5}),)))

    if _GEOCODE.search(norm):
        name = (place_candidates(text) or [subject])[0]
        if len(name) >= 2:
            query = {"q": name, "limit": 3}
            needs.append(
                Need("geocode", (("geocode", query), ("geocode_open_meteo", query),
                                 ("geonames", query)))
            )  # fmt: skip

    if _NEAR.search(norm):
        for category, pattern in _AMENITIES:
            if re.search(pattern, norm):
                needs.append(
                    Need("places", (("places", {**point, "category": category, "radius_m": 3000,
                                                "limit": 20}),),
                         note=f"Around the centre of {here.name} (the user's own location is "
                              "not known or used).")
                )  # fmt: skip
                break

    if len(places) >= 2 and _ROUTE.search(norm):
        a, b = places[0], places[1]
        needs.append(
            Need("route", (("routes", {"from_lat": a.latitude, "from_lon": a.longitude,
                                       "to_lat": b.latitude, "to_lon": b.longitude}),),
                 note=f"From {a.name} to {b.name} by road.")
        )  # fmt: skip

    if _FLIGHTS.search(norm) and _FLIGHTS_NOW.search(norm):
        box = {"lamin": here.latitude - 1, "lomin": here.longitude - 1,
               "lamax": here.latitude + 1, "lomax": here.longitude + 1}  # fmt: skip
        needs.append(Need("flights", (("flights", box),), note=f"Around {here.name} (±1°)."))

    if _TIME.search(norm):
        needs.append(Need("time", (("local_time", {"timezone": _zone(norm, places)}),)))

    if _NEWS.search(norm):
        news_query = subject if len(subject) >= 4 else "Uzbekistan"
        needs.append(Need("news", (("news_search", {"q": news_query, "limit": 10}),)))

    return needs[:MAX_NEEDS]
