"""Web routing evaluation: one decision per question, measured against labelled sets.

Only the routing decision is measured here, never answer quality or a live provider.
"""

from __future__ import annotations

import json
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Any

from ezo_api.apis.router import plan
from ezo_api.core.web_routing import route_web
from ezo_api.weather import default_place, wants_weather

KINDS = (
    "chat",
    "world_fact",
    "time_dependent",
    "web_search",
    "data_api",
    "library",
    "file_op",
    "mixed",
)
WEB = frozenset({"world_fact", "time_dependent", "web_search", "mixed"})
_HOME = default_place("Xatirchi")
_TODAY = date(2026, 12, 6)


def data_api(text: str) -> bool:
    """As in production with web search configured: news goes to web research, not to the
    news API."""
    needs = plan(text, default=_HOME, today=_TODAY)
    return wants_weather(text) or any(n.topic != "news" for n in needs)


def route_case(case: Mapping[str, Any]) -> str:
    return route_web(
        str(case["text"]),
        previous_user=case.get("previous"),
        library_scope=bool(case.get("library_scope")),
        attachments=bool(case.get("attachments")),
        data_api=data_api,
    ).kind


@dataclass
class SetResult:
    name: str
    total: int
    correct: int
    wrong: list[str] = field(default_factory=list)
    over_routed: list[str] = field(default_factory=list)  # chat sent to the web
    under_routed: list[str] = field(default_factory=list)  # web question kept as chat

    @property
    def accuracy(self) -> float:
        return self.correct / self.total if self.total else 1.0

    def as_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "total": self.total,
            "correct": self.correct,
            "accuracy": round(self.accuracy, 4),
            "wrong": self.wrong,
            "over_routed": self.over_routed,
            "under_routed": self.under_routed,
        }


def evaluate_cases(name: str, cases: Iterable[Mapping[str, Any]]) -> SetResult:
    result = SetResult(name, 0, 0)
    for case in cases:
        result.total += 1
        got = route_case(case)
        expected = str(case["expect"])
        if got == expected:
            result.correct += 1
            continue
        result.wrong.append(str(case["id"]))
        if expected == "chat" and got in WEB:
            result.over_routed.append(str(case["id"]))
        if expected in WEB and got == "chat":
            result.under_routed.append(str(case["id"]))
    return result


def evaluate_files(paths: Iterable[Path]) -> dict[str, Any]:
    sets = []
    for path in paths:
        if not path.exists():
            continue
        data = json.loads(path.read_text(encoding="utf-8"))
        sets.append(evaluate_cases(path.stem, data["cases"]).as_dict())
    return {"sets": sets}
