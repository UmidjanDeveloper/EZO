"""Hamroh's Atlas commands: what the words ask the digital twin to show or do.

"Xatirchining raqamli egizagini ko'rsat", "3D kartani och", "Dehqonobodni ko'rsat",
"Eng muammoli mahallalar qaysilar?", "Xaritani yop", "Oldingi mahallaga qayt" and "Endi shu
mahalladagi maktablarni ko'rsat" are commands for Hamroh's own map and its imported, dated
figures. They are recognised here deterministically (Latin and Cyrillic Uzbek, dialect,
Russian and English), before any web search: a question about Xatirchi's own data must
never be answered from the internet, and a legal question never opens the map.

The web app has the same rules in ``apps/web/lib/intent/command.ts``; both return the same
structured shape, so the screen and the voice use one result.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from ezo_api.core import dialect
from ezo_api.core.text import normalize
from ezo_api.district.platform import XATIRCHI_AREAS
from ezo_api.translation.translit import to_latin

KINDS = (
    "open_map",
    "status",
    "select_area",
    "problems",
    "indicator",
    "streets",
    "simulate",
    "forecast",
    "compare",
    "objects",
    "close",
    "back",
)
"""Every command kind (the web router uses the same names)."""

LAYERS = {
    "school": r"maktab|школ|schools?",
    "kindergarten": r"bog'?cha|bogcha|bolalar bog|детск\w* сад|садик|kindergarten",
    "hospital": r"kasalxona|shifoxona|больниц|hospital",
    "clinic": r"poliklinika|klinika|qvp|оилавий|поликлиник|clinic",
    "gas": r"\bgaz\b|gaz ta'?minot|газ|\bgas\b",
    "power": r"elektr|svet|электр|power|electricity",
    "water": r"ichimlik suv|suv ta'?minot|\bsuv\b|вод[аыу]|water",
    "road": r"\byo'?l(lar)?\b|дорог|\broads?\b",
    "construction": r"qurilish|стро[ий]|construction",
}

INDICATORS = {
    "unemployment": r"ishsiz|безработ|bezrabot|unemploy",
    "poverty": r"kambag'?al|бедност|bednost|poverty",
    "tax_arrears": r"soliq qarz|налогов\w* задолж|tax arrears",
    "employment": r"bandlik darajas|занятост|employment rate",
    "population": r"aholi soni|население|population",
}

_LEGAL = re.compile(
    r"lex\.?uz|modda|konstitu|qonun(?!iy)|farmon|kodeks|qaror(?:i|lar)\b|\d+\s*-?\s*sonli"
    r"|\b(?:pq|pf|vmq)\s*-?\s*\d|статья|закон|указ\b|постановлени|кодекс|конституц"
    r"|\barticle\s+\d|\bdecree|\blaw\b"
)
_ELSEWHERE = re.compile(
    r"ob-?havo|havo qanday|погод|weather|telegram|jo'?nat|internetdan|yangilik|новост"
    r"|(?<!ochib )(?<!ko'rsatib )(?<!korsatib )(?<!chiqarib )\byubor"
)
_PLACE = re.compile(
    r"[xh][ao]t[iy]?rch|khat[iy]?rch|хатирч|yangirabot|янгиработ|\btuman|\bmahalla|район"
)
_SHOW = re.compile(
    r"ko'?rsat|ko'?rinsin|chiqar|ochib|\boch\b|\bochgin|\bochvor|ochib yubor|namoyish"
    r"|покаж|pokaj|откро|otkro|выведи|\bshow\b|\bopen\b|\bdisplay\b|bring up"
)
_TWIN = re.compile(r"raqamli\s*egiza[kg]|цифров\w*\s*двойник|sifrovo\w*\s*dvoynik|digital\s*twin")
_ATLAS = re.compile(r"(?:^|\s)(?:atlas|атлас)(?:ni|ga)?(?:$|[\s.!?,])")
_MAP = re.compile(
    r"(?:^|\s)(?:[xh]arita|karta|карт[ауеы]?|kart[aue]?|map\b)"
    r"|(?:3|uch|три)\s*-?\s*[dд]\b"
)
_CLOSE = re.compile(
    r"(?:[xh]arita|karta|atlas|карт|kart|map)\w*\s+(?:ni\s+)?(?:yop|berk|o'?chir)"
    r"|\byop(?:ib qo'?y|gin)?\b"
    r"|закр|zakro|убери карт|close (?:the )?(?:map|atlas)|hide (?:the )?map"
)
_BACK = re.compile(
    r"oldingi\s+(?:mahalla|joy|hudud|tanlov)|orqaga qayt|avvalgi\s+mahalla"
    r"|предыдущ|predidush|назад к|previous (?:mahalla|area|one)|go back"
)
_HERE = re.compile(
    r"\bshu\s+(?:mahalla|joy|hudud)|\bu\s+mahalla|bu\s+mahalla|этой махалл|etoy mahall"
    r"|в этом|this (?:mahalla|area)|\bthere\b"
)
_STATUS = re.compile(
    r"(?:bugungi|hozirgi|umumiy|joriy)\s+(?:[xh]olat|ahvol|axvol|vaziyat)"
    r"|(?:[xh]olati|a[hx]voli)\s+(?:qanday|qanaqa|qalay)"
    r"|tuman(?:i|ning)?\s+(?:[xh]olat|a[hx]vol)|состояни|situation|status\b|how is .{0,20} doing"
)
_PROBLEMS = re.compile(
    r"muammoli|muammo\w*\s+(?:bor|ko'?p)|ortda qol|orqada qol|xavfli\s+mahalla"
    r"|проблемн|problemn|отста|problem (?:areas|mahallas)|at[- ]risk|worst"
)
_WHERE_HIGH = re.compile(
    r"qayerda|qaysi\s+mahalla|eng\s+yuqori|eng\s+ko'?p|где|gde|which mahalla|where"
)
_STREETS = re.compile(r"ko'?cha|bino|улиц|ulits|здани|zdani|\bstreets?\b|\bbuildings?\b")
_SIMULATE = re.compile(
    r"ssenariy|simulyat|сценари|scenario|ajratsak|ajratilsa|sarflasak|yo'?naltirsak"
    r"|what if|если выдел"
)
_FORECAST = re.compile(r"prognoz|bashorat|forecast|прогноз")
_COMPARE = re.compile(
    r"o'?tgan yil|avvalgi yil|oldingi yil|прошл\w* год|proshl\w* god|last year|year ago"
)
# "Uyshun mahallasi nega ishlamayapti?" asks the people responsible (the District Center's
# question to the mahalla), not for a map.
_WHY = re.compile(r"\bnega\b|nima uchun|sababi|почему|pochemu|\bwhy\b|ishlamayap|qilmayap")
_QUESTION_ONLY = re.compile(r"\bnima\b|\bqachon\b|degani|what is|что такое|yaratilganmi")


def _texts(text: str) -> str:
    """The words as said, their Latin reading and the literary reading of dialect, in one
    lowercase string without apostrophe variants (so every rule sees every form)."""
    latin = normalize(to_latin(text))
    return "\n".join(dict.fromkeys([normalize(text), latin, dialect.both(latin)]))


def _key(name: str) -> str:
    return normalize(name).replace("'", "")


# Names that are also everyday words or other places: only with the word "mahalla".
_COMMON = {
    _key(n)
    for n in (
        "Yangi",
        "Samarqand",
        "Maydon",
        "Saroy",
        "Tinchlik",
        "Madaniyat",
        "Guliston",
        "Mustaqillik",
        "Istiqlol",
        "Do'stlik",
        "Navro'z",
        "Navbahor",
        "Farovon",
        "Paxtakor",
        "Zarafshon",
        "Langar",
    )
}
_AREAS = sorted(((_key(name), name) for name in XATIRCHI_AREAS), key=lambda kv: -len(kv[0]))


def find_area(text: str) -> str | None:
    """The Xatirchi mahalla named in the text (exact catalogue name), if exactly one."""
    flat = _texts(text).replace("'", "")
    found: list[str] = []
    for key, name in _AREAS:
        pattern = (
            r"(?<![a-z])" + re.escape(key) + r"(?:ni|ga|da|dagi|ning|dan|ga|ка|ни|га)?(?![a-z])"
        )
        if not re.search(pattern, flat):
            continue
        if key in _COMMON and not (
            re.search(re.escape(key) + r"\w*\s+mahalla", flat)
            # "Mustaqillikni ko'rsat": a short command naming it with a show verb.
            or (
                len(text.split()) <= 3
                and re.search(re.escape(key) + r"(?:ni|ga)?\s+(?:ko'?rsat|och|tanla)", flat)
            )
        ):
            continue
        if any(key in other for other in (_key(f) for f in found)):
            continue  # "Yangi qurilish" already matched; "Yangi" inside it is not another
        found.append(name)
    return found[0] if len(found) == 1 else None


@dataclass(frozen=True, slots=True)
class AtlasCommand:
    kind: str
    visualization: str
    """atlas_map, atlas_blocks, atlas_trend, atlas_decision, atlas_compare or none."""
    selected_area: str | None = None
    indicator: str | None = None
    layer: str | None = None
    needs_context: bool = False
    """The command refers to an earlier mahalla ("shu mahalla", "oldingi")."""

    def as_dict(self) -> dict[str, str | bool | None]:
        return {
            "kind": self.kind,
            "visualization": self.visualization,
            "selected_area": self.selected_area,
            "indicator": self.indicator,
            "layer": self.layer,
            "needs_context": self.needs_context,
        }


def _indicator(q: str) -> str | None:
    return next((key for key, pattern in INDICATORS.items() if re.search(pattern, q)), None)


def _layer(q: str) -> str | None:
    return next((key for key, pattern in LAYERS.items() if re.search(pattern, q)), None)


def atlas_command(text: str) -> AtlasCommand | None:
    """The Atlas command in the words, or None when they ask for something else."""
    q = _texts(text)
    if not q.strip() or _LEGAL.search(q) or _ELSEWHERE.search(q):
        return None
    if _WHY.search(q) and not _SHOW.search(q):
        return None
    place = bool(_PLACE.search(q))
    show = bool(_SHOW.search(q))
    area = find_area(text)
    mapword = bool(_MAP.search(q) or _ATLAS.search(q) or _TWIN.search(q))
    if _CLOSE.search(q) and (mapword or len(text.split()) <= 3):
        return AtlasCommand("close", "none")
    if _BACK.search(q):
        return AtlasCommand("back", "atlas_map", needs_context=True)
    if _SIMULATE.search(q) and re.search(
        r"bandlik|ish o'?rin|занятост|jobs?\b|employment|milliard|mlrd|mln|million", q
    ):
        return AtlasCommand("simulate", "atlas_decision", indicator="employment")
    indicator = _indicator(q)
    if _FORECAST.search(q) and (indicator or place):
        return AtlasCommand("forecast", "atlas_trend", area, indicator or "unemployment")
    layer = _layer(q)
    here = bool(_HERE.search(q))
    if (
        layer
        and (here or area)
        and (show or re.search(r"qaysi|qancha|nechta|bormi|list|сколько|какие", q))
    ):
        return AtlasCommand("objects", "atlas_map", area, layer=layer, needs_context=not area)
    if _STREETS.search(q) and (show or re.search(r"3\s*d", q)) and (place or area or mapword):
        return AtlasCommand("streets", "atlas_blocks", area)
    if _COMPARE.search(q) and re.search(r"solishtir|taqqosla|сравн|sravn|compare|farq", q):
        return AtlasCommand(
            "compare", "atlas_compare", area, indicator or "unemployment", needs_context=here
        )
    if _PROBLEMS.search(q) and (place or re.search(r"mahalla|hudud|махалл|район|areas?", q)):
        return AtlasCommand("problems", "atlas_map", indicator="problems")
    if indicator and _WHERE_HIGH.search(q):
        return AtlasCommand("indicator", "atlas_map", area, indicator)
    if _STATUS.search(q) and place:
        return AtlasCommand("status", "atlas_map", area)
    if area and (show or re.search(r"mahalla", q)) and not _QUESTION_ONLY.search(q):
        return AtlasCommand("select_area", "atlas_map", area)
    if not show and _QUESTION_ONLY.search(q):
        return None  # "Raqamli egizak nima?" is a question, not a command
    if _TWIN.search(q) or _ATLAS.search(q):
        return AtlasCommand("open_map", "atlas_map", area)
    if _MAP.search(q) and (show or place) and not re.search(r"bank|plastik|kredit|банк", q):
        return AtlasCommand("open_map", "atlas_map", area)
    return None
