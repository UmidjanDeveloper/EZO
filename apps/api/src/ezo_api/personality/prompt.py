"""System prompt composition.

The prompt is assembled from stable parts first (identity, traits, rules) and
volatile parts last (memories, date), which keeps provider-side prompt caching
effective.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime

from ezo_api.personality.profile import ContextMode, HumorLevel, PersonalityProfile


@dataclass(frozen=True, slots=True)
class PromptMemory:
    memory_type: str
    category: str
    content: str


@dataclass(frozen=True, slots=True)
class PromptContext:
    mode: ContextMode
    language: str
    language_is_fixed: bool
    humor: HumorLevel
    now: datetime
    project_name: str | None = None
    project_description: str | None = None
    memories: Sequence[PromptMemory] = ()
    agent_instructions: str = ""
    voice: bool = False
    """The user is speaking and will hear the reply through text-to-speech."""
    sources: str = ""
    """Numbered sources with citation rules (empty when nothing was retrieved)."""
    notes: Sequence[str] = ()
    """Facts about how information was gathered (e.g. web search unavailable)."""
    user_first_name: str | None = None
    """What the person is called; Hamroh addresses them by it."""
    user_role: str = "user"
    """"hokim" is always addressed by title, never by name."""


HOKIM_TITLE = {
    "uz": "Hurmatli tuman hokimi",
    "ru": "Уважаемый хоким района",
    "en": "Dear District Hokim",
}


def first_name(user: object) -> str | None:
    """The first name to call someone by: the one they gave, else the first word of their
    display name (never a placeholder such as "Owner" or an email address)."""
    given = (getattr(user, "first_name", None) or "").strip()
    if given:
        return given[:100]
    words = (getattr(user, "display_name", None) or "").split()
    if not words or "@" in words[0] or words[0].lower() in {"owner", "admin", "user"}:
        return None
    return words[0][:100]


def addressing(ctx: PromptContext) -> str:
    """How Hamroh addresses this person."""
    if ctx.user_role == "hokim":
        title = HOKIM_TITLE.get(ctx.language, HOKIM_TITLE["uz"])
        return (
            "The user is the district hokim (head of the district administration). Whenever "
            f'you address them directly, always say "{title}" (in Uzbek always '
            f'"{HOKIM_TITLE["uz"]}"), for example at the start of a reply or a greeting. Never '
            "call the hokim by a personal name, and stay respectful and concise."
        )
    name = (ctx.user_first_name or "").strip()
    if not name:
        return ""
    return (
        f"The user's name is {name}. Address them by this name when you address them "
        "directly (for example in a greeting or at the start of a reply), politely with "
        '"siz" in Uzbek; do not repeat the name in every sentence.'
    )


def build_system_prompt(profile: PersonalityProfile, ctx: PromptContext) -> str:
    sections: list[str] = [profile.identity]

    sections.append("Personality: " + "; ".join(profile.traits) + ".")
    sections.append("Rules:\n" + "\n".join(f"- {rule}" for rule in profile.rules))

    humor_rule = profile.humor_levels.get(ctx.humor)
    if humor_rule:
        sections.append(f"Humor: {humor_rule}")

    mode = profile.mode(ctx.mode)
    sections.append(f"Current context: {mode.label}. Style: {mode.style}")

    language_name = profile.languages.get(ctx.language, ctx.language)
    if ctx.language_is_fixed:
        sections.append(
            f"Always answer in {language_name}, unless the user explicitly asks "
            "for another language."
        )
    else:
        sections.append(
            f"The user's last message appears to be in {language_name}. Answer in the language "
            "the user is writing in (Uzbek, English or Russian). If unsure, use Uzbek."
        )

    sections.append(addressing(ctx))

    if ctx.voice:
        sections.append(
            "Voice conversation: the user is talking to you out loud and will HEAR your reply "
            "spoken by a speech synthesizer. Talk like a person in a natural conversation: "
            "short spoken sentences (usually 1-4), no Markdown, no lists, tables, code blocks, "
            "emojis or URLs. If a topic needs detail, give the essence and offer to continue "
            "or to show it in text."
        )

    if ctx.agent_instructions:
        sections.append(ctx.agent_instructions.strip())

    if ctx.project_name:
        project = f'The conversation belongs to the user\'s project "{ctx.project_name}".'
        if ctx.project_description:
            project += f" Project description: {ctx.project_description}"
        sections.append(project)

    if ctx.memories:
        lines = "\n".join(f"- ({m.category}) {m.content}" for m in ctx.memories)
        sections.append(
            "What you remember about the user (from earlier conversations; may be outdated, "
            "use only when relevant, do not recite it unprompted):\n" + lines
        )

    if ctx.notes:
        sections.append("Notes about this turn:\n" + "\n".join(f"- {note}" for note in ctx.notes))

    if ctx.sources:
        sections.append(ctx.sources)

    sections.append(f"Current date and time: {ctx.now:%Y-%m-%d %H:%M} ({ctx.now.tzname()}).")
    return "\n\n".join(section for section in sections if section)
