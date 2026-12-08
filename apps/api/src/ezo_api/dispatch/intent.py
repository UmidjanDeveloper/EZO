"""Which chat messages are about Telegram dispatches (all matched on `normalize`d text)."""

from __future__ import annotations

import re

from ezo_api.core.text import normalize

# Words ending in -ga that are not people ("menga ayt" is a question to Optimus itself).
_NOT_PEOPLE = (
    "menga|senga|kimga|bizga|sizga|o'zimga|bunga|shunga|nimaga|qachonga|qayerga|ertaga|indinga|"
    "bugunga|keyinga|oxiriga|telegramga|o'zbekchaga|inglizchaga|ruschaga|tiliga|hisobotga"
)
# Spoken requests often come as the verbal noun ("xabar yuborish"), "-sin"/"-ishingiz" or the
# passive a live voice assistant uses when it passes the order on ("yuborilsin", "aytilsin").
_ASK = (
    r"(i?b\s+qo'y\w*|i?b\s+ber\w*|ingiz|ing|gin|ish(ingiz|ing)?|sin|sangiz|ngiz|ng|"
    r"il(sin|sa\s+bo'ladi|ishi\s+kerak))?"
)
# "Umidga ayt / yetkaz (yetqaz, etkaz) / eslat / bildir / buyur / tushuntir / uqtir /
# xabar ber": an order to pass something on to that person. ("Aliyevga topshirilsin" and
# "tayinlansin" assign an appeal or a letter: the chancery register, not a message.)
_TELL = (
    rf"(ayt{_ASK}|y?et[kq][ai]z{_ASK}|eslat{_ASK}|bildir{_ASK}|"
    rf"buyur{_ASK}|tushuntir{_ASK}|uqtir{_ASK}|"
    rf"xabar\s+(ber|yubor|qil|jo'nat){_ASK})\b"
)
PERSON = re.compile(
    rf"\b(?!(?:{_NOT_PEOPLE})\b)[a-z'ʻ’]{{3,}}(ga|ka|qa|larga)\s+(\S+\s+){{0,8}}?{_TELL}"
)
MEETING = re.compile(r"\b(yig'ilish|majlis|kengash|soveshchaniye|uchrashuv|planyorka)\w*")
BROADCAST = re.compile(
    rf"\b(barchaga|hammaga|hammasiga|barcha\s+\w+(ga|larga)|ro'yxatdagilarga|xodimlarga)\b|"
    rf"{_TELL}|\b(chaqir|taklif\s+qil|ogohlantir)\w*"
)
# "Umidga yubor: ..." — sending words right after a named person (files are excluded below).
PERSON_SEND = re.compile(
    rf"\b(?!(?:{_NOT_PEOPLE})\b)[a-z'ʻ’]{{3,}}(ga|ka|qa|larga)\s+"
    rf"(yubor|jo'nat|yoz){_ASK}\b"
)
# "Umiddan so'ra, nimaga qimagan", "Madamga so'rab qo'y": a question to a person.
_NOT_SOURCES = "mendan|sendan|bizdan|sizdan|kimdan|undan|bundan|shundan|internetdan|telegramdan"
PERSON_ASK = re.compile(
    rf"\b(?!(?:{_NOT_PEOPLE}|{_NOT_SOURCES})\b)[a-z'ʻ’]{{3,}}(ga|ka|qa|larga|dan|lardan)\s+"
    rf"(\S+\s+){{0,10}}?(so'ra|surishtir|aniqla){_ASK}\b"
)
# "Umidni chaqir": one person in the accusative. ("Orqada qolganlarni ogohlantir" warns
# a group through the District Center, which has its own flow.)
_NOT_PEOPLE_ACC = (
    "buni|shuni|uni|nimani|kimni|meni|seni|bizni|sizni|o'zimni|o'zingni|hammasini|barchasini"
)
PERSON_CALL = re.compile(
    rf"\b(?!(?:{_NOT_PEOPLE_ACC})\b)(?![a-z'ʻ’]*(?:gan|lar)ni\b)[a-z'ʻ’]{{3,}}ni\s+"
    rf"(\S+\s+){{0,6}}?(chaqir|xabardor\s+qil){_ASK}\b"
)
# "Umid nimaga topshiriqni qimagan, so'ra": why + ask, the person named without a case ending.
WHY_ASK = re.compile(
    rf"\b(nimaga|nega|nima\s+uchun|nima\s+sababdan)\b.*\b(so'ra|surishtir){_ASK}\b"
)
TELEGRAM_SEND = re.compile(
    r"\btelegram(\s+bot\w*)?(\s+orqali|dan|ga)?\s+(\S+\s+){0,12}?(yoz|yubor|jo'nat)\w*"
)
# "Ertaga soat 9 da yig'ilish borligini Umidga yozish": a meeting, a person, a send verb
# at the end (Uzbek word order). Letters and minutes stay with the chancery drafter.
PERSON_MEETING = re.compile(
    rf"\b(?!(?:{_NOT_PEOPLE})\b)[a-z'ʻ’]{{3,}}(ga|ka|qa|larga)\s+(\S+\s+){{0,10}}?"
    rf"(yoz|yubor|jo'nat){_ASK}\b"
)
LETTERS = re.compile(r"\b(xat|maktub|ariza|bayonnoma|so'rovnoma|rasmiy\s+so'rov)\w*")
NAMED = re.compile(rf"\b(?!(?:{_NOT_PEOPLE})\b)[a-z'ʻ’]{{3,}}(ga|ka|qa|larga)\b")
# Sending a file from the computer is JARVIS's job (approved device steps), not a dispatch.
FILES = re.compile(
    r"\b(fayl\w*|pdf\w*|hujjat\w*|papka\w*|downloads|yuklamalar\w*|word\w*|excel\w*|"
    r"rasm\w*|skrinshot\w*|file|folder)\b"
)

STATUS = re.compile(
    r"\b(kim(lar)?\s+(keladi|kelmaydi|kela\s+olmaydi|qatnashadi|javob\s+ber\w*)|"
    r"kela\s+olmay\w*|qatnashmay\w*|nechta(si)?\s+(odam\s+)?keladi|necha\s+kishi\s+keladi|"
    r"(yig'ilish|majlis|topshiriq)\w*\s+(bo'yicha\s+)?(javob|natija|hisobot)\w*|"
    r"javob\s+berma\w*|kim\s+qabul\s+qil\w*)"
)
REPORT_OUT = re.compile(
    r"\b(hisobot|natija)\w*\b.*\b(telegram\w*|word|docx|fayl\w*|yubor\w*|jo'nat\w*|tayyorla\w*)"
)

CONFIRM = re.compile(
    r"^(ha+|xa+|ha\s+yubor\w*|yubor\w*|jo'nat\w*|tasdiqla\w*|mayli|ok|okay|albatta|to'g'ri|"
    r"ha,?\s+to'g'ri\w*|ha,?\s+yubor\w*|yes|send( it)?|да|отправь\w*)[\s.!]*$"
)
CANCEL = re.compile(
    r"^(yo'q|yoq|bekor\s+qil\w*|bekor|yuborma\w*|to'xta\w*|kerak\s+emas|no|cancel|нет|отмена)[\s.!]*$"
)


# "Umidjonga xabar yuborilsin: ertaga soat 16:00 da ..." after a read-back: a send order.
_SEND_GO = re.compile(r"^(yubor|jo'nat|yetkaz|ayt|eslat|ket)\w*$")
# Words that carry no content of their own in such an order.
_FILLER = frozenset(
    "xabar xabari xabarni ha xa mayli iltimos shu shuni bu buni unga ularga endi hozir darhol "
    "tez zudlik bilan ham haqida borligini bor telegram telegramdan orqali matn ovozli "
    "hammaga barchaga xodimlarga sifatida tarzda deb degan".split()
)
_WORD = re.compile(r"[a-z'ʻ’]+|\d+")


def _stem(word: str) -> str:
    return word if word.isdigit() else word[:5]


def restates(text: str, draft_words: str) -> bool:
    """A send order that only repeats the pending draft, nothing new in it.

    A live voice assistant passes the owner's "ha" on as a whole sentence ("Umidjonga xabar
    yuborilsin: ertaga soat 16:00 da Ushun mahallasida yig'ilish"). That confirms the draft;
    a sentence with any new name, number or word ("soat 10 da", "boshqa") does not.
    """
    norm = normalize(text)
    words = _WORD.findall(norm)
    if not words or len(words) > 40 or norm.rstrip().endswith("?"):
        return False
    if not any(_SEND_GO.match(w) for w in words):
        return False
    known = {_stem(w) for w in _WORD.findall(normalize(draft_words))}
    for word in words:
        if _SEND_GO.match(word) or word in _FILLER or (len(word) <= 2 and not word.isdigit()):
            continue
        if _stem(word) not in known:
            return False
    return True


_CYRILLIC = re.compile(r"[\u0400-\u04ff]")


def _latin(text: str) -> str:
    """Normalized Latin text: a Cyrillic transcript ("Умидга айт") is transliterated."""
    if _CYRILLIC.search(text):
        from ezo_api.translation.translit import to_latin

        text = to_latin(text)
    return normalize(text)


def wants_dispatch(text: str) -> bool:
    """A request to tell, ask or call someone (or everyone) through Telegram."""
    norm = _latin(text)
    if FILES.search(norm):
        return False
    if (
        PERSON.search(norm)
        or PERSON_ASK.search(norm)
        or WHY_ASK.search(norm)
        or PERSON_CALL.search(norm)
    ):
        return True
    # Bare "send/write to X" is a dispatch unless a letter or minutes are being sent.
    if PERSON_SEND.search(norm) and not LETTERS.search(norm):
        return True
    if TELEGRAM_SEND.search(norm) and NAMED.search(norm):
        return True
    if MEETING.search(norm) and PERSON_MEETING.search(norm) and not LETTERS.search(norm):
        return True
    return bool(MEETING.search(norm) and BROADCAST.search(norm))


def wants_status(text: str) -> bool:
    return bool(STATUS.search(normalize(text)))


def wants_report_out(text: str) -> bool:
    norm = normalize(text)
    return bool(REPORT_OUT.search(norm)) and bool(
        MEETING.search(norm) or re.search(r"\b(topshiriq|xabar|javob)\w*", norm)
    )


def is_confirm(text: str) -> bool:
    return len(text) <= 60 and bool(CONFIRM.match(normalize(text).strip(" ,")))


def is_cancel(text: str) -> bool:
    return len(text) <= 60 and bool(CANCEL.match(normalize(text).strip(" ,")))
