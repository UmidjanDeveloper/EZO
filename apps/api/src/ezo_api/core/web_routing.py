"""Does a message need the internet, and what kind of lookup is it?

Deterministic and transparent (like `core.intent` and `core.grounding`): every decision
names its reason, and the same text always gets the same route. Kinds:

- "chat": greetings, opinions, creative writing, translation, text editing, arithmetic,
  the clock. Never sent to a search provider.
- "world_fact": a verifiable fact about the world that does not change often
  ("iPhone 16 qachon chiqarilgan?", "Who won the 2022 World Cup?").
- "time_dependent": the answer changes over time: office holders, latest versions,
  today's events, figures ("Hozir O'zbekiston prezidenti kim?", "Bugun dunyoda nima bo'ldi?").
- "web_search": the user explicitly asks to search the internet.
- "data_api": one of Hamroh's public data APIs answers it (weather, exchange rates, ...).
- "library": the conversation is scoped to a knowledge library: its files only, nothing
  private goes to a web search provider.
- "file_op": an operation on files the user attached (or a recognised PDF operation).
- "mixed": find something online, then make a file of it.

A bare follow-up ("Samarqandda-chi?", "Uning hozirgi rahbari-chi?", "Qaysi sanada?") is
read together with the previous question of the conversation.

A model-based classifier is deliberately not added on every turn (latency and cost); the
research agent's query planner already rewrites follow-ups with the earlier question.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass
from typing import Literal

from ezo_api.core.grounding import freshness, needs_grounding
from ezo_api.core.text import normalize

RouteKind = Literal[
    "chat", "world_fact", "time_dependent", "web_search", "data_api", "library", "file_op", "mixed"
]
WEB_KINDS = frozenset({"world_fact", "time_dependent", "web_search", "mixed"})

# Event verbs that make "qachon" a question about the world (not "qachon kelasan?").
_UZ_EVENT = (
    r"chiq|bo'lib o't|tug'il|vafot|ochil|qabul qil|boshlan|tugag|o'tkazil|e'lon qil|"
    r"tashkil|asos sol|saylan|tayinlan|ixtiro|kashf|qurilgan|mustaqil"
)
_WORLD_FACT = re.compile(
    r"(\b(?:tumani|viloyati|shahri|тумани|вилояти|шаҳри)\s+(?:haqida|ҳақида)\b|"
    rf"\bqachon\b.{{0,40}}\b({_UZ_EVENT})|\b({_UZ_EVENT})\w*\s+qachon\b|"
    r"\bkim\b.{0,25}\b(yutdi|yutgan|g'olib|chempion|saylandi|tayinlandi|ixtiro qil|kashf)\w*|"
    r"\b(prezident|bosh vazir|vazir|rais|hokim|rahbar|direktor|chempion|g'olib)\w*\b.{0,25}"
    r"\bkim\b|\bkim\b.{0,25}\b(prezident|bosh vazir|chempion)\w*|"
    r"\b(eng )?(so'nggi|oxirgi|yangi)\b.{0,30}\bversiya|\bversiyasi\b.{0,10}\b(qaysi|nechanchi)|"
    r"\bqaysi (sanada|yili|yilda)\b|"
    r"\bkim\b.{0,15}\b(yozgan|ixtiro qilgan|kashf qilgan|asos solgan|qurgan|yaratgan)\b|"
    r"\b(yozgan|ixtiro qilgan|kashf qilgan|asos solgan|qurgan|yaratgan)\b.{0,15}\bkim\b|"
    r"\bwhen (was|were|did|is|will|does)\b|"
    r"\bwho (won|invented|founded|discovered|wrote|composed|painted|directed|built|created)\b|"
    r"\bwhich (country|city|team|club|company|nation|player)\b.{0,30}"
    r"\b(won|hosted|invented|founded|leads|produces)\b|"
    r"\bwho is the (current )?(president|prime minister|ceo|winner|champion|mayor|governor|"
    r"head|leader)\b|\b(latest|newest|current) (version|release)\b|"
    r"\bкогда\b.{0,30}\b(вышел|вышла|вышло|выйдет|был|была|было|произош|основан|родил|умер|"
    r"принят|состоял|изобрет)|\bкто (сейчас|сегодня|выиграл|победил|стал|изобрел|основал|"
    r"написал|открыл|построил|создал)\b|"
    r"\bкто\b.{0,20}\b(президент|премьер|министр|глава|чемпион|хоким)|"
    r"\b(последн|новейш)\w* верси|"
    r"\bқачон\b.{0,30}\b(чиқ|бўлиб ўт|туғил|очил|қабул қил)|\bким\b.{0,20}\b(ютди|ғолиб)|"
    r"\b(президент|ҳоким|раҳбар)\w*\b.{0,20}\bким\b)"
)
# Today's events: "Bugun dunyoda nima bo'ldi?" (not "Senga nima bo'ldi?").
_EVENTS = re.compile(
    r"(\b(dunyo|bugun|kecha|shu hafta|o'tgan hafta|mamlakat|o'zbekiston|jahon|toshkent)\w*\b"
    r".{0,30}\b(nima bo'ldi|nima sodir|nimalar bo'l|qanday voqea|voqealar)|"
    r"\bqanday voqealar\b|"
    r"\bwhat happened\b.{0,25}\b(today|yesterday|this week|last week|recently|in the world|"
    r"news)\b|\bin the news\b|"
    r"\b(today'?s|latest) (news|events|headlines)\b|"
    r"\bчто (произошло|случилось)\b.{0,25}\b(сегодня|вчера|в мире|в стране|на этой неделе)|"
    r"\b(дунё|бугун)\w*\b.{0,30}\bнима бўлди)"
)
# Who holds an office: always time-dependent (people change).
_OFFICE = re.compile(
    r"(\b(prezident|bosh vazir|vazir|rais|hokim|rahbar|direktor|boshlig'i)\w*\b.{0,25}\bkim\b|"
    r"\bkim\b.{0,25}\b(prezident|bosh vazir|hokim|rahbar)\w*|"
    r"\bwho is the (current )?(president|prime minister|ceo|mayor|governor|head|leader)\b|"
    r"\bкто\b.{0,20}\b(президент|премьер|министр|глава|хоким|руководит)|"
    r"\b(президент|ҳоким|раҳбар)\w*\b.{0,20}\bким\b)"
)
_NOW = re.compile(
    r"\b(hozir(gi)?|amaldagi|joriy|bugun(gi)?|so'nggi|oxirgi|eng yangi|current(ly)?|"
    r"latest|newest|today|now|сейчас|сегодня|текущ|последн|новейш|ҳозир|бугун)"
)
# The user explicitly asks for the internet.
_ASKS_WEB = re.compile(
    r"(internetdan|internetda|internet orqali|\bgoogle\w*\b|\bweb\w* (qidir|search)|"
    r"saytlardan|onlayn (qidir|top)|internet\s+(qidiruvi|qidir|orqali)|"
    r"search (the )?(web|internet|online)|look (it )?up online|"
    r"\b(find|search|look up|check)\b.{0,60}\b(online|on the internet|on the web)\b|"
    r"найди в интернете|в интернете|поищи в сети|гугл|интернетдан)"
)
_ASKS_FILE = re.compile(
    r"\b(word|docx|excel|xlsx|pdf|pptx|taqdimot|prezentatsiya|slayd|hisobot fayl|fayl(ga)?|"
    r"presentation|slides|spreadsheet|report file|презентаци|документ word|таблиц)\w*\b"
    r".{0,40}\b(qil|tayyorla|yarat|tuz|yasa|make|create|build|prepare|сделай|подготовь|"
    r"создай)\w*|\b(qil|tayyorla|yarat|tuz|make|create|prepare|сделай|подготовь|создай)\w*\b"
    r".{0,40}\b(word|docx|excel|xlsx|pdf|pptx|taqdimot|prezentatsiya|presentation|slides|"
    r"spreadsheet|презентаци)"
)
# Never research: creative writing, text editing, the clock, arithmetic.
_CREATIVE = re.compile(
    r"\b(she'r|hikoya|ertak|qo'shiq|insho|esse|latifa|poem|story|song|joke|essay|стих|рассказ|"
    r"сказк|песн|шутк|шеър|ҳикоя)\w*\b"
)
_WRITE_VERB = re.compile(r"\b(yoz|to'qi|tuz|write|compose|tell|напиши|сочини|расскажи|ёз)\w*")
_EDIT = re.compile(
    r"\b(tahrir(la|ini)? qil|qisqartir|qayta yoz|imlo|xatolarini tuzat|uslubini|rewrite|"
    r"proofread|edit (this|the|my)|paraphrase|отредактируй|исправь ошибки|перепиши|сократи)"
)
_CLOCK = re.compile(
    r"(\b(bugun|ertaga|kecha)\b.{0,12}\b(qaysi|nechanchi)\b.{0,6}\b(sana|kun)|\bsoat necha\b|"
    r"\bwhat (day|time|date) is it\b|\bкакое сегодня число\b|\bкоторый час\b|\bсоат неча\b)"
)
_ARITHMETIC = re.compile(
    r"\d\s*[-+*/x×÷^]\s*\d|\bkvadrat|\bildiz|\bfoizi\b|\bsquare root|"
    r"\d+\s*(plus|minus|times|multiplied by|divided by|плюс|минус|умножить на|разделить на|"
    r"qo'shuv|ayiruv|karra|ko'paytir\w*|bo'lin\w*)\s*\d"
)
_PRICE_QUESTION = re.compile(r"\?|\b(qancha|how much|what is|what's|сколько|какая|какой|қанча)\b")
# Prices change: "Какая сейчас цена на золото?", "price of bitcoin".
_PRICE = re.compile(r"\b(narx(i|lari)?|price( of)?|cost of|цен[аы]|стоимост\w*|нарх(и)?)\b")
_GREETING = re.compile(
    r"^\s*(salom|assalomu alaykum|qalaysan|yaxshimisiz|rahmat|hello|hi|hey|thanks|"
    r"привет|здравствуй|спасибо|салом|раҳмат)\b"
)
# A short message that only makes sense after the previous question.
_FOLLOW_UP = re.compile(
    r"(^\s*([\w'-]+\s+){0,3}[\w']+(-| )chi\s*[?!.]*\s*$|"
    r"^\s*(qaysi (sanada|yili|yilda|kuni)|qachon|nega|qayerda|kim|qancha|nechta|"
    r"when|where|who|why|how many|когда|где|кто|сколько|почему)\s*[?!.]*\s*$|"
    r"^\s*(what about|and (in|for|the)|how about)\b.{0,40}$|"
    r"^\s*а\s+(в|во|на|у|кто|когда|где|сколько)?\s*[\w-]+.{0,30}\?\s*$|"
    r"^\s*(uning|unda|u yerda|ularning|its|his|her|their|его|её|их)\b.{0,40}\?\s*$)"
)
_CHI = re.compile(r"(-| )chi\b\s*[?!.]*\s*$")
# A question to or about the people talking ("Qaysi yili tug'ilgansan?", "When did you
# start?"): personal, not a fact about the world.
_ADDRESSED = re.compile(
    r"(\b\w+(dingmi|ding|sanmi|san|sizmi|ganmisiz|amiz|aylik)\b|\b(sen|seni|senga|sening|"
    r"siz|sizga|sizning|you|your|ты|тебя|тебе|вы|вас|вам|сен|сиз)\b)"
)


@dataclass(frozen=True, slots=True)
class WebRoute:
    kind: RouteKind
    reason: str
    query: str
    """The text to search with: a follow-up joined with the question it continues."""
    follow_up: bool = False

    @property
    def needs_web(self) -> bool:
        return self.kind in WEB_KINDS


def is_follow_up(text: str) -> bool:
    lowered = normalize(text)
    if len(lowered.split()) > 6:
        return False
    if _FOLLOW_UP.search(lowered):
        return True
    # A bare place name ("Xatirchi?", "Samarqand?") right after a question about places.
    if len(lowered.split()) <= 2 and lowered.rstrip().endswith("?"):
        from ezo_api.core.grounding import place_context
        from ezo_api.weather import places_in

        return place_context(text) is not None or bool(places_in(text))
    return False


def resolve_follow_up(previous: str, text: str) -> str:
    """A standalone search text for a bare follow-up: the earlier question plus the new
    part ("Hozir O'zbekiston prezidenti kim?" + "Fransiyada-chi?")."""
    tail = _CHI.sub("", text.strip()).strip(" ?!.")
    earlier = previous.strip()
    return f"{earlier} — {tail}" if tail else earlier


def is_chat(text: str) -> str | None:
    """Why this message is chat or a text task that must not open research (None: it is not)."""
    lowered = normalize(text)
    if _ARITHMETIC.search(lowered) and not _WORLD_FACT.search(lowered):
        return "arithmetic"
    if _CREATIVE.search(lowered) and _WRITE_VERB.search(lowered):
        return "creative"
    if _EDIT.search(lowered):
        return "text_edit"
    if _CLOCK.search(lowered):
        return "clock"
    if _GREETING.search(lowered) and len(lowered.split()) <= 5:
        return "greeting"
    from ezo_api.translation.requests import wants_translation

    if wants_translation(text):
        return "translation"
    return None


def route_web(
    text: str,
    *,
    previous_user: str | None = None,
    library_scope: bool = False,
    attachments: bool = False,
    data_api: Callable[[str], bool] | None = None,
) -> WebRoute:
    """The route of one message. `previous_user` is the conversation's previous user
    message (for follow-ups); `data_api` says whether a public data API answers a text."""
    if library_scope:
        return WebRoute("library", "library_scope", text)
    if attachments:
        return WebRoute("file_op", "attachments", text)
    from ezo_api.documents.pdf.requests import parse_pdf_request

    if parse_pdf_request(text):
        return WebRoute("file_op", "pdf_operation", text)

    if previous_user and is_follow_up(text):
        earlier = route_web(previous_user, data_api=data_api)
        if earlier.kind in WEB_KINDS or earlier.kind == "data_api":
            query = resolve_follow_up(earlier.query, text)
            kind: RouteKind = earlier.kind
            if kind in WEB_KINDS and (
                kind == "web_search"
                or _NOW.search(normalize(text))
                or _OFFICE.search(normalize(query))
            ):
                kind = "time_dependent"  # "Uning hozirgi rahbari-chi?": who holds it now
            return WebRoute(kind, f"follow_up:{earlier.reason}", query, follow_up=True)

    chat = is_chat(text)
    if chat is not None:
        return WebRoute("chat", chat, text)
    lowered = normalize(text)
    wants_file = bool(_ASKS_FILE.search(lowered))
    if _ASKS_WEB.search(lowered):
        return WebRoute("mixed" if wants_file else "web_search", "asks_for_web", text)
    if data_api is not None and data_api(text):
        return WebRoute("data_api", "data_api", text)
    world = bool(_WORLD_FACT.search(lowered))
    events = bool(_EVENTS.search(lowered))
    if world and not events and _ADDRESSED.search(lowered) and not _OFFICE.search(lowered):
        return WebRoute("chat", "personal", text)
    grounded = needs_grounding(text)
    price = bool(_PRICE.search(lowered) and _PRICE_QUESTION.search(lowered))
    if not (world or events or grounded or price):
        return WebRoute("chat", "no_lookup", text)
    if wants_file:
        return WebRoute("mixed", "lookup_then_file", text)
    if _OFFICE.search(lowered):
        return WebRoute("time_dependent", "office_holder", text)
    if price:
        return WebRoute("time_dependent", "price", text)
    fresh = freshness(text)
    if events or fresh == "news":
        return WebRoute("time_dependent", "events", text)
    if world and _NOW.search(lowered):
        return WebRoute("time_dependent", "current_fact", text)
    if world:
        return WebRoute("world_fact", "world_fact", text)
    if fresh == "volatile":
        return WebRoute("time_dependent", "volatile_fact", text)
    return WebRoute("world_fact", "lookup", text)
