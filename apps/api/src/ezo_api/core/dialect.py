"""Uzbek dialect and colloquial speech → the literary forms the rest of Hamroh expects.

People do not speak the textbook: Toshkent "qivossiz", Navoiy/Samarqand qipchoq
"boratti", Xorazm "geldi", the clipped "opkel", and Russian office words ("otchot",
"planyorka", "zayavka"). Intent rules, memory slots and recall are written against
literary Uzbek, so an utterance is read in both forms: the user's own words are never
replaced (they are stored and shown as said); a standardised reading is added next to
them where it differs.

Rules are whole-word and conservative: a form is rewritten only when it cannot be a
different literary word.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from ezo_api.core.text import normalize

# Whole words (after apostrophe unification and lower-casing).
_WORDS: dict[str, str] = {
    # Pronouns and question words
    "manga": "menga",
    "sanga": "senga",
    "mani": "meni",
    "sani": "seni",
    "qayoqqa": "qayerga",
    "qayaqqa": "qayerga",
    "qayga": "qayerga",
    "qatta": "qayerda",
    "qattan": "qayerdan",
    "nimaga": "nega",
    "nimishga": "nega",
    "nimuchun": "nega",
    "neyay": "nima qilay",
    "qanaqa": "qanday",
    "shunaqa": "shunday",
    "bunaqa": "bunday",
    "unaqa": "unday",
    "nimala": "nimalar",
    "hamma-hammasi": "hammasi",
    # Clipped verb forms
    "opkel": "olib kel",
    "opke": "olib kel",
    "opkeling": "olib keling",
    "obkel": "olib kel",
    "obber": "olib ber",
    "oberin": "olib bering",
    "obbering": "olib bering",
    "opqo'y": "olib qo'y",
    "kerakmas": "kerak emas",
    "bilmiman": "bilmayman",
    "bimiman": "bilmayman",
    "bilmadim-u": "bilmadim",
    "qimadim": "qilmadim",
    "qimiman": "qilmayman",
    "qiberin": "qilib bering",
    "qiberasizmi": "qilib berasizmi",
    "qilvoring": "qilib yuboring",
    "qivoring": "qilib yuboring",
    "qivor": "qilib yubor",
    "ochvor": "ochib yubor",
    "yozvor": "yozib yubor",
    "o'chirvor": "o'chirib yubor",
    "jo'natvor": "jo'natib yubor",
    "ko'rsatvor": "ko'rsatib yubor",
    "aytvor": "aytib yubor",
    "bo'pti": "bo'ldi",
    "bo'ptimi": "bo'ldimi",
    "bo'mapti": "bo'lmapti",
    "yo'g'-e": "yo'q",
    "yo'g'e": "yo'q",
    "xo'p-xo'p": "xo'p",
    "kevotti": "kelyapti",
    "kevossiz": "kelyapsiz",
    "ketvotti": "ketyapti",
    "ketvoman": "ketyapman",
    "qivotti": "qilyapti",
    "qivoman": "qilyapman",
    "qivossiz": "qilyapsiz",
    "qivossan": "qilyapsan",
    "qivommiz": "qilyapmiz",
    # Khorezm (oghuz) k → g
    "geldi": "keldi",
    "geldim": "keldim",
    "gel": "kel",
    "gelin": "keling",
    "geling": "keling",
    "getdi": "ketdi",
    "getdim": "ketdim",
    "gerak": "kerak",
    "gerakmi": "kerakmi",
    "yoqmi": "yo'qmi",
    # Russian office words heard in hokimiyat speech
    "otchot": "hisobot",
    "otchyot": "hisobot",
    "otchet": "hisobot",
    "otchotni": "hisobotni",
    "otchetni": "hisobotni",
    "planyorka": "yig'ilish",
    "planyorkada": "yig'ilishda",
    "soveshaniya": "yig'ilish",
    "soveshaniyada": "yig'ilishda",
    "soveshchaniye": "yig'ilish",
    "zayavka": "ariza",
    "zayavkani": "arizani",
    "spravka": "ma'lumotnoma",
    "spravkani": "ma'lumotnomani",
    "dogovor": "shartnoma",
    "dogovorni": "shartnomani",
    "prikaz": "buyruq",
    "prikazni": "buyruqni",
    "rasporyajeniye": "farmoyish",
    "nachalnik": "rahbar",
    "nachalnikka": "rahbarga",
    "rayon": "tuman",
    "rayonda": "tumanda",
    "oblast": "viloyat",
    "oblastga": "viloyatga",
    "xokim": "hokim",
    "xokimga": "hokimga",
    "xokimiyat": "hokimiyat",
    "xokimiyatga": "hokimiyatga",
    "xokimiyatda": "hokimiyatda",
    "zvonit": "qo'ng'iroq",
    "zvon": "qo'ng'iroq",
    "telefon qil": "qo'ng'iroq qil",
    "srok": "muddat",
    "sroki": "muddati",
    "porucheniye": "topshiriq",
    "porucheniya": "topshiriq",
}

# Toshkent colloquial present continuous: -voman/-vossan/-votti/-vommiz/-vossiz/-vopti.
# These endings do not end literary words.
_ENDINGS: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"(\w{2,})vom?man$"), r"\1yapman"),
    (re.compile(r"(\w{2,})vossan$"), r"\1yapsan"),
    (re.compile(r"(\w{2,})vossiz$"), r"\1yapsiz"),
    (re.compile(r"(\w{2,})vommiz$"), r"\1yapmiz"),
    (re.compile(r"(\w{2,})vot(?:ti|di)$"), r"\1yapti"),
    (re.compile(r"(\w{2,})vopti$"), r"\1yapti"),
)
# "-vor" ("chiqarvoring", "o'qivorsin"): the verb is done for someone, "-(i)b yubor".
_VOR = re.compile(r"([\w']{3,}?)vor(ing|gin|sin|ingiz)?$")
_VOWELS = set("aeiouoʻ'")
# Qipchoq present continuous (Navoiy, Xatirchi, Samarqand, Jizzax): "boratti", "kelatman".
# Only for known verb stems: "davlatti", "xizmatti" are spoken accusatives of nouns.
_QIPCHOQ_STEMS = (
    "bor kel qil ayt ol ber ket yoz ko'r tur yur o't chiq kir bil sot yot ich ye sur "
    "yig' ishlat chaqir yubor qo'y tush ur yut tap"
).split()
_QIPCHOQ_ENDINGS = {
    "atti": "yapti",
    "atirman": "yapman",
    "atman": "yapman",
    "atsan": "yapsan",
    "atsiz": "yapsiz",
    "atmiz": "yapmiz",
    "atibdi": "yapti",
}
for _stem in _QIPCHOQ_STEMS:
    for _ending, _literary in _QIPCHOQ_ENDINGS.items():
        _WORDS.setdefault(_stem + _ending, _stem + _literary)
_KEEP: set[str] = set()
_TOKEN = re.compile(r"[\w'-]+", re.UNICODE)


@dataclass(frozen=True, slots=True)
class Reading:
    text: str
    """The standardised reading (lower-case, literary forms)."""
    changes: tuple[tuple[str, str], ...]
    """(as said, literary) pairs, in order."""

    @property
    def changed(self) -> bool:
        return bool(self.changes)


def _word(word: str) -> str:
    if word in _WORDS:
        return _WORDS[word]
    if word in _KEEP or len(word) < 6:
        return word
    for pattern, replacement in _ENDINGS:
        new, count = pattern.subn(replacement, word)
        if count:
            return new
    if (vor := _VOR.fullmatch(word)) is not None:
        stem = vor.group(1)
        link = "b" if stem[-1] in _VOWELS else "ib"
        return f"{stem}{link} yubor{vor.group(2) or ''}"
    return word


def standardize(text: str) -> Reading:
    """A literary reading of colloquial / dialect Uzbek (other languages pass unchanged)."""
    lowered = normalize(text)
    changes: list[tuple[str, str]] = []
    # Two-word forms first ("telefon qil").
    for phrase, literary in _WORDS.items():
        if " " in phrase and re.search(rf"(?<!\w){re.escape(phrase)}(?!\w)", lowered):
            lowered = re.sub(rf"(?<!\w){re.escape(phrase)}(?!\w)", literary, lowered)
            changes.append((phrase, literary))

    def swap(match: re.Match[str]) -> str:
        word = match.group(0)
        literary = _word(word)
        if literary != word:
            changes.append((word, literary))
        return literary

    standardized = _TOKEN.sub(swap, lowered)
    return Reading(standardized, tuple(changes))


def both(text: str) -> str:
    """The text as said plus its literary reading when they differ (for matching rules)."""
    reading = standardize(text)
    return f"{normalize(text)}\n{reading.text}" if reading.changed else normalize(text)
