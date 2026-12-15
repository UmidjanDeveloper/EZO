"""Meeting recordings and transcripts by speaker.

A meeting has several voices. ElevenLabs Scribe can label who spoke each word
(diarization: speaker_0, speaker_1 …); this module turns those words, or a pasted
transcript with "Name: text" lines, into speaker turns with talk time, so the user can
name the speakers ("speaker_1" → "Hokim o'rinbosari") and turn the result into minutes.

Speaker labels say only that two stretches of speech sound like the same voice: they are
not identities, and a name is what the user gives them. Audio is never stored.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from typing import Any

MAX_SEGMENTS = 600
MAX_SPEAKERS = 12
_LABELLED = re.compile(
    r"^\s*(?:\[(?P<bracket>[^\]]{1,40})\]|(?P<plain>[^\W\d][\w .'’‘ʻʼ-]{0,38}?|"
    r"speaker[_ ]?\d{1,2}|spiker[_ ]?\d{1,2}|спикер[_ ]?\d{1,2}))\s*[:：—-]\s+(?P<text>.+)$",
    re.IGNORECASE,
)
_TIMESTAMP = re.compile(r"^\s*\[?\(?(?P<clock>\d{1,2}:\d{2}(?::\d{2})?)\)?\]?\s*")
SECONDS_PER_WORD = 0.45


def _seconds(clock: str) -> float:
    total = 0.0
    for part in clock.split(":"):
        total = total * 60 + int(part)
    return total


@dataclass(frozen=True, slots=True)
class Segment:
    speaker: str
    text: str
    start: float = 0.0
    end: float = 0.0

    def as_dict(self) -> dict[str, object]:
        return {
            "speaker": self.speaker,
            "text": self.text,
            "start": round(self.start, 2),
            "end": round(self.end, 2),
        }


@dataclass(frozen=True, slots=True)
class MeetingTranscript:
    segments: list[Segment]
    language: str | None
    provider: str
    diarized: bool


def segments_from_words(words: Iterable[Mapping[str, Any]]) -> list[Segment]:
    """Consecutive words of one speaker become one turn (Scribe's word list)."""
    segments: list[Segment] = []
    speaker: str | None = None
    parts: list[str] = []
    start = end = 0.0

    def close() -> None:
        text = "".join(parts).strip()
        if speaker is not None and text:
            segments.append(Segment(speaker, " ".join(text.split()), start, end))

    for word in words:
        kind = word.get("type", "word")
        if kind == "audio_event":
            continue
        text = word.get("text")
        if not isinstance(text, str):
            continue
        label = word.get("speaker_id")
        who = label if isinstance(label, str) and label else (speaker or "speaker_0")
        if kind == "word" and who != speaker:
            close()
            speaker, parts = who, []
            start = float(word.get("start") or 0.0)
        parts.append(text)
        if word.get("end") is not None:
            end = float(word["end"])
        if len(segments) >= MAX_SEGMENTS:
            break
    close()
    return segments[:MAX_SEGMENTS]


def parse_transcript(text: str) -> list[Segment]:
    """Speaker turns from a pasted transcript: "Ism: matn", "[Ism] matn", "SPEAKER_01: …".
    Unlabelled lines continue the previous speaker; a transcript with no labels at all is
    one speaker's text."""
    segments: list[Segment] = []
    stamps: list[float | None] = []
    for raw in text.splitlines():
        stamp = _TIMESTAMP.match(raw)
        line = _TIMESTAMP.sub("", raw).strip()
        if not line:
            continue
        match = _LABELLED.match(line)
        if match and len(match.group("text").strip()) > 0:
            label = (match.group("bracket") or match.group("plain") or "").strip()
            words = label.split()
            if 0 < len(words) <= 4:
                segments.append(Segment(label, match.group("text").strip()))
                stamps.append(_seconds(stamp.group("clock")) if stamp else None)
                if len(segments) >= MAX_SEGMENTS:
                    break
                continue
        if segments:
            last = segments[-1]
            segments[-1] = Segment(last.speaker, f"{last.text} {line}")
        else:
            segments.append(Segment("speaker_0", line))
            stamps.append(_seconds(stamp.group("clock")) if stamp else None)
        if len(segments) >= MAX_SEGMENTS:
            break
    return _timed(segments, stamps)


def _timed(segments: list[Segment], stamps: list[float | None]) -> list[Segment]:
    """Times from the transcript's own [mm:ss] stamps: each turn lasts until the next one
    starts (the last one about as long as its words take to say). Without a stamp on every
    turn, or with stamps out of order, the turns stay untimed rather than guessed."""
    known = [stamp for stamp in stamps if stamp is not None]
    if not segments or len(known) != len(segments) or known != sorted(known):
        return segments
    timed: list[Segment] = []
    for index, (segment, start) in enumerate(zip(segments, known, strict=True)):
        following = known[index + 1] if index + 1 < len(known) else None
        spoken = max(1.0, len(segment.text.split()) * SECONDS_PER_WORD)
        end = following if following is not None and following > start else start + spoken
        timed.append(Segment(segment.speaker, segment.text, start, end))
    return timed


def speakers(segments: Iterable[Segment]) -> list[dict[str, object]]:
    """Each speaker's turns, words and talk time, the most talkative first."""
    stats: dict[str, dict[str, float]] = {}
    order: list[str] = []
    for segment in segments:
        if segment.speaker not in stats:
            if len(order) >= MAX_SPEAKERS:
                continue
            order.append(segment.speaker)
            stats[segment.speaker] = {"turns": 0, "words": 0, "seconds": 0.0}
        entry = stats[segment.speaker]
        entry["turns"] += 1
        entry["words"] += len(segment.text.split())
        entry["seconds"] += max(0.0, segment.end - segment.start)
    total_words = sum(e["words"] for e in stats.values()) or 1
    total_seconds = sum(e["seconds"] for e in stats.values())
    rows = []
    for name in order:
        entry = stats[name]
        share = entry["seconds"] / total_seconds if total_seconds else entry["words"] / total_words
        rows.append(
            {
                "id": name,
                "turns": int(entry["turns"]),
                "words": int(entry["words"]),
                "seconds": round(entry["seconds"], 1),
                "share": round(share, 3),
            }
        )
    rows.sort(key=lambda row: float(str(row["share"])), reverse=True)
    return rows


def notes(segments: Iterable[Segment], names: Mapping[str, str]) -> str:
    """The transcript as "Name: text" lines, with the names the user gave the speakers."""
    lines: list[str] = []
    for segment in segments:
        name = " ".join((names.get(segment.speaker) or segment.speaker).split())[:60]
        if lines and lines[-1].startswith(name + ": "):
            lines[-1] += " " + segment.text
        else:
            lines.append(f"{name}: {segment.text}")
    return "\n".join(lines)
