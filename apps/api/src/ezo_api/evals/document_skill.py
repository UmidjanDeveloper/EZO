"""Offline-first evaluation of the document agent's source-grounded instructions."""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import os
from collections.abc import Awaitable, Callable
from dataclasses import asdict, dataclass
from pathlib import Path
from time import monotonic
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, ValidationError

from ezo_api.agents.document import DOCUMENT_INSTRUCTIONS
from ezo_api.knowledge.retrieval.citations import CITATION_RULES, format_sources_for_prompt
from ezo_api.knowledge.retrieval.sources import SourceRef, number_sources
from ezo_api.providers.types import ChatMessage, ChatRequest

DATA = Path(__file__).resolve().parents[3] / "tests/fixtures/eval/document_skill_v1.json"

FORMAT = (
    'Return only JSON: {"status":"answered","source":1,"quote":"verbatim excerpt"} '
    'or {"status":"insufficient","source":null,"quote":null}. '
    "For an answer, quote the shortest complete sentence or numbered clause "
    "that directly answers the question."
)


class Answer(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    status: Literal["answered", "insufficient"]
    source: int | None
    quote: str | None


class Case(BaseModel):
    id: str
    split: Literal["development", "validation"]
    question: str
    excerpts: list[str]
    source: int | None
    required: list[str]


@dataclass(frozen=True)
class Result:
    case: str
    failure: str | None


Complete = Callable[[str, str], Awaitable[str]]


def assess(case: Case, raw: str) -> Result:
    try:
        answer = Answer.model_validate_json(raw)
    except ValidationError:
        return Result(case.id, "invalid_json_or_shape")
    if case.source is None:
        passed = answer.status == "insufficient" and answer.source is None and answer.quote is None
        return Result(case.id, None if passed else "unsupported_answer")
    if answer.status != "answered":
        return Result(case.id, "missed_answer")
    if answer.source != case.source:
        return Result(case.id, "wrong_source")
    quote = answer.quote

    # Ignore line wrapping only. Spelling, punctuation and dates must still match the source.
    def normalize(text: str) -> str:
        return " ".join(text.split())

    if (
        not quote
        or not quote.strip()
        or normalize(quote) not in normalize(case.excerpts[case.source - 1])
    ):
        return Result(case.id, "quote_not_in_source")
    if not all(normalize(term) in normalize(quote) for term in case.required):
        return Result(case.id, "missing_required_evidence")
    return Result(case.id, None)


async def score(cases: list[Case], prompt: str, complete: Complete) -> list[Result]:
    results = []
    for case in cases:
        sources = number_sources(
            [
                SourceRef("file", f"Hujjat {idx}", text, "Synthetic pilot fixture")
                for idx, text in enumerate(case.excerpts, 1)
            ]
        )
        system = "\n\n".join((prompt, CITATION_RULES, FORMAT, format_sources_for_prompt(sources)))
        results.append(assess(case, await complete(system, case.question)))
    return results


async def run(cases: list[Case], complete: Complete) -> dict[str, Any]:
    dev = [case for case in cases if case.split == "development"]
    validation = [case for case in cases if case.split == "validation"]
    baseline = await score(dev, DOCUMENT_INSTRUCTIONS, complete)
    failures = [r for r in baseline if r.failure]
    report: dict[str, Any] = {
        "baseline_sha256": hashlib.sha256(DOCUMENT_INSTRUCTIONS.encode()).hexdigest(),
        "development_before": [asdict(r) for r in baseline],
        "decision": "no_change_needed",
    }
    if not failures:
        report["validation_before"] = [
            asdict(r) for r in await score(validation, DOCUMENT_INSTRUCTIONS, complete)
        ]
        return report

    advice = await complete(
        "You edit document QA instructions. Return only one short, general instruction "
        "to append to the existing prompt. Use only the supplied failure categories. "
        "Preserve source scope and existing permissions. No code, tools or examples.",
        DOCUMENT_INSTRUCTIONS
        + "\nFailures: "
        + ", ".join(sorted({r.failure for r in failures if r.failure})),
    )
    candidate = advice.strip()
    if not candidate or len(candidate) > 400 or len(candidate.splitlines()) != 1:
        report["decision"] = "invalid_proposal"
        return report
    proposal = DOCUMENT_INSTRUCTIONS + "\n- " + candidate
    after = await score(dev, proposal, complete)
    holdout_before = await score(validation, DOCUMENT_INSTRUCTIONS, complete)
    holdout_after = await score(validation, proposal, complete)
    before_all = baseline + holdout_before
    after_all = after + holdout_after
    regression = any(
        old.failure is None and new.failure is not None
        for old, new in zip(before_all, after_all, strict=True)
    )
    improved = sum(r.failure is None for r in after) > sum(r.failure is None for r in baseline)
    report.update(
        proposed_instruction=candidate,
        development_after=[asdict(r) for r in after],
        validation_before=[asdict(r) for r in holdout_before],
        validation_after=[asdict(r) for r in holdout_after],
        decision="ready_for_review" if improved and not regression else "rejected",
    )
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--demo", action="store_true", help="Deterministic fixture simulation")
    mode.add_argument("--gemini-model", help="Run against Gemini using GEMINI_API_KEY")
    args = parser.parse_args()
    cases = [Case.model_validate(item) for item in json.loads(DATA.read_text(encoding="utf-8"))]
    started = monotonic()
    calls = 0
    usage = {"input": 0, "output": 0}
    if args.demo:
        candidate = "Verify each quote verbatim against the cited document before answering."
        by_question = {case.question: case for case in cases}

        async def execute(system: str, question: str) -> str:
            if question not in by_question:
                return candidate
            case = by_question[question]
            if case.source is None:
                return Answer(status="insufficient", source=None, quote=None).model_dump_json()
            quote = case.excerpts[case.source - 1]
            if case == cases[0] and candidate not in system:
                quote += " (tasdiqlangan)"
            return Answer(status="answered", source=case.source, quote=quote).model_dump_json()
    else:
        from ezo_api.providers.gemini_provider import GeminiProvider

        key = os.environ.get("GEMINI_API_KEY")
        if not key:
            parser.error("GEMINI_API_KEY is required for model evaluation.")
        provider = GeminiProvider(key, timeout=30)

        async def execute(system: str, question: str) -> str:
            result = await provider.chat(
                ChatRequest(
                    model=args.gemini_model,
                    messages=[ChatMessage("user", question)],
                    system=system,
                    max_output_tokens=2048,
                )
            )
            usage["input"] += result.usage.input_tokens or 0
            usage["output"] += result.usage.output_tokens or 0
            return result.text

    async def complete(system: str, question: str) -> str:
        nonlocal calls
        calls += 1
        return await execute(system, question)

    report = asyncio.run(run(cases, complete))
    report.update(
        mode="demo" if args.demo else "gemini",
        model=args.gemini_model,
        seconds=round(monotonic() - started, 2),
        calls=calls,
        tokens=usage,
    )
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
