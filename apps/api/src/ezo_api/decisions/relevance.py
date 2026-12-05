"""How much a new act matters to a district/city hokimiyat — read without a model.

Points (shown to the owner as reasons, never hidden):
- the President's decree/resolution/order: +4; Cabinet of Ministers: +3; a law: +2;
  a ministry or agency order: +1; another district's council: 0 (unless it is the owner's);
- the owner's region or district named in the issuer or title: +4;
- the owner's own topics in the title: +2 each (at most +4);
- local-government words in the title (hokim, tuman, mahalla, hudud …): +1 each (at most +2).
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from ezo_api.core.text import normalize

_LOCAL_WORDS = (
    "hokim",
    "tuman",
    "shahar",
    "mahalla",
    "mahalliy",
    "hudud",
    "viloyat",
    "joylarda",
    "aholi",
    "tadbirkor",
    "bandlik",
    "kambagʻal",
    "kambag'al",
)
_STOP = frozenset({"viloyati", "viloyat", "tumani", "tuman", "shahri", "shahar", "va", ""})


@dataclass(frozen=True, slots=True)
class Score:
    points: int
    reasons: list[str]


def _norm(text: str) -> str:
    return normalize(text).replace("ʻ", "'").replace("‘", "'").replace("’", "'").replace("`", "'")


def _stem(term: str) -> str:
    """Uzbek turns a final k/q into g/gʻ before a vowel suffix ("bandlik" → "bandligini"),
    so a word ending in k/q also matches without its last letter."""
    return term[:-1] if len(term) >= 5 and term[-1] in "kq" else term


def mentions(term: str, text: str) -> bool:
    return _stem(term) in text


def terms(raw: str) -> list[str]:
    """Owner-entered words or phrases, comma/line separated, normalised."""
    return [t for t in (_norm(p).strip() for p in re.split(r"[,;\n]", raw or "")) if len(t) >= 3]


def place_words(region: str) -> list[str]:
    """Place names from "Navoiy viloyati, Xatirchi tumani" → ["navoiy", "xatirchi"]."""
    words = [w for w in re.split(r"[\s,;]+", _norm(region)) if w not in _STOP and len(w) >= 3]
    return list(dict.fromkeys(words))


def score(*, title: str, issuer: str, doc_type: str, region: str = "", keywords: str = "") -> Score:
    points = 0
    reasons: list[str] = []
    who = _norm(issuer)
    text = _norm(title)
    if "prezident" in who and "administratsiya" not in who and "huzuridagi" not in who:
        points += 4
        reasons.append(f"Prezident hujjati ({doc_type or 'hujjat'})")
    elif "vazirlar mahkamasining" in who:
        points += 3
        reasons.append("Vazirlar Mahkamasi qarori")
    elif doc_type == "Qonun":
        points += 2
        reasons.append("Qonun")
    elif "kengash" in who:
        pass
    elif who:
        points += 1
        reasons.append("Vazirlik/idora hujjati")
    places = [p for p in place_words(region) if p in who or p in text]
    if places:
        points += 4
        reasons.append("Hududingiz tilga olingan: " + ", ".join(places))
    topics = [t for t in terms(keywords) if mentions(t, text)]
    if topics:
        points += min(4, 2 * len(topics))
        reasons.append("Mavzularingiz: " + ", ".join(topics[:4]))
    local = [w for w in _LOCAL_WORDS if mentions(_norm(w), text)]
    if local:
        points += min(2, len(local))
        reasons.append("Joylardagi ish: " + ", ".join(local[:3]))
    return Score(points=min(points, 10), reasons=reasons)
