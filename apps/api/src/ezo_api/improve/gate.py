"""Self-test gate: deterministic checks of the routing and language code Hamroh runs on.

Every suite runs offline in milliseconds and calls no model and no paid API. A change is
applied only while every required suite meets its threshold; the result is stored so the
admin sees what each change was checked against.
"""

from __future__ import annotations

import json
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

CASES = Path(__file__).with_name("gate_cases.json")
# The labelled web-routing sets live with the tests; a deployment without them skips the suite.
ROUTING_SETS = Path(__file__).resolve().parents[3] / "tests" / "fixtures" / "eval"


@dataclass
class SuiteResult:
    key: str
    total: int = 0
    correct: int = 0
    threshold: float = 0.95
    required: bool = True
    skipped: bool = False
    failures: list[dict[str, str]] = field(default_factory=list)

    @property
    def accuracy(self) -> float:
        return self.correct / self.total if self.total else 1.0

    @property
    def passed(self) -> bool:
        return self.skipped or self.accuracy >= self.threshold

    def as_dict(self) -> dict[str, Any]:
        return {
            "key": self.key,
            "total": self.total,
            "correct": self.correct,
            "accuracy": round(self.accuracy, 4),
            "threshold": self.threshold,
            "required": self.required,
            "skipped": self.skipped,
            "passed": self.passed,
            "failures": self.failures[:20],
        }


def _check(
    key: str,
    cases: list[dict[str, Any]],
    run: Callable[[str], str],
    threshold: float,
) -> SuiteResult:
    result = SuiteResult(key, threshold=threshold)
    for case in cases:
        result.total += 1
        got = run(str(case["text"]))
        expected = str(case["expect"])
        if got == expected:
            result.correct += 1
        else:
            result.failures.append({"text": str(case["text"]), "expected": expected, "got": got})
    return result


def _agent(text: str) -> str:
    from ezo_api.core.intent import classify_intent

    return classify_intent(text).intent.value


def _recurring(text: str) -> str:
    from ezo_api.schedule.requests import wants_schedule

    return "yes" if wants_schedule(text) else "no"


def _dialect(text: str) -> str:
    from ezo_api.core import dialect

    return dialect.standardize(text).text


def _recall(text: str) -> str:
    from ezo_api.memory.recall import wants_recall

    return "yes" if wants_recall(text) else "no"


def _web_routing() -> SuiteResult:
    from ezo_api.evals.routing import evaluate_files

    result = SuiteResult("web_routing", threshold=0.95)
    paths = sorted(ROUTING_SETS.glob("web_routing_*.json")) if ROUTING_SETS.is_dir() else []
    if not paths:
        result.skipped = True
        return result
    for found in evaluate_files(paths)["sets"]:
        result.total += int(found["total"])
        result.correct += int(found["correct"])
        result.failures.extend(
            {"text": str(case_id), "expected": found["name"], "got": "wrong"}
            for case_id in found["wrong"]
        )
    return result


def run() -> dict[str, Any]:
    """All suites; `passed` only when every required suite meets its threshold."""
    started = time.perf_counter()
    cases = json.loads(CASES.read_text(encoding="utf-8"))
    suites = [
        _check("agent_selection", cases["agent_selection"], _agent, 0.98),
        _check("recurring_jobs", cases["recurring_jobs"], _recurring, 0.98),
        _check("dialect", cases["dialect"], _dialect, 0.95),
        _check("recall", cases["recall"], _recall, 0.95),
        _web_routing(),
    ]
    return {
        "passed": all(s.passed for s in suites if s.required),
        "suites": [s.as_dict() for s in suites],
        "duration_ms": int((time.perf_counter() - started) * 1000),
    }
