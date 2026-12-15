"""Routing evaluation over the versioned dataset (tests/fixtures/eval/web_routing_v1.json).

Deterministic assertions only, no model and no network: this measures the routing
decision, not answer quality or any live provider.
"""

import json
from collections import Counter
from datetime import date
from pathlib import Path

import pytest

from ezo_api.apis.router import plan
from ezo_api.core.web_routing import route_web
from ezo_api.weather import default_place, wants_weather

DATASET = Path(__file__).parents[1] / "fixtures" / "eval" / "web_routing_v1.json"
DATA = json.loads(DATASET.read_text(encoding="utf-8"))
_HOME = default_place("Xatirchi")


def data_api(text: str) -> bool:
    """As in production with web search configured: news goes to web research, not to the
    news API (EzoCore._wants_live_data)."""
    needs = plan(text, default=_HOME, today=date(2026, 12, 6))
    return wants_weather(text) or any(n.topic != "news" for n in needs)


def route(case: dict) -> str:
    return route_web(
        case["text"],
        previous_user=case.get("previous"),
        library_scope=bool(case.get("library_scope")),
        attachments=bool(case.get("attachments")),
        data_api=data_api,
    ).kind


def test_dataset_shape() -> None:
    cases = DATA["cases"]
    assert DATA["version"] and len(cases) >= 50
    assert len({c["id"] for c in cases}) == len(cases)
    assert {c["lang"] for c in cases} == {"uz-latn", "uz-cyrl", "ru", "en"}
    assert all(c["expect"] in DATA["kinds"] for c in cases)


@pytest.mark.parametrize(
    "case", [c for c in DATA["cases"] if "mandatory" in c], ids=lambda c: c["id"]
)
def test_mandatory_cases_route_exactly(case: dict) -> None:
    assert route(case) == case["expect"], case["text"]


def test_routing_accuracy_and_no_needless_research() -> None:
    cases = DATA["cases"]
    wrong = [(c["id"], c["text"], c["expect"], route(c)) for c in cases if route(c) != c["expect"]]
    accuracy = 1 - len(wrong) / len(cases)
    print(f"routing accuracy {accuracy:.3f} ({len(cases) - len(wrong)}/{len(cases)})")
    for row in wrong:
        print("  miss:", row)
    # Chat must never be sent to a search provider (cost, privacy, latency).
    web = {"world_fact", "time_dependent", "web_search", "mixed"}
    over = [c["id"] for c in cases if c["expect"] == "chat" and route(c) in web]
    assert over == []
    # A question that needs the internet must not be answered from memory.
    under = [c["id"] for c in cases if c["expect"] in web and route(c) not in web]
    assert under == []
    assert accuracy >= 0.95, wrong
    print("per kind:", dict(Counter(c["expect"] for c in cases)))


HELDOUT = [
    Path(__file__).parents[1] / "fixtures" / "eval" / f"web_routing_heldout_v{n}.json"
    for n in (1, 2)
]


@pytest.mark.parametrize("path", HELDOUT, ids=lambda p: p.stem)
def test_heldout_routing_accuracy(path: Path) -> None:
    """Questions written apart from the rules (v1 measured 41/48 before its fixes; v2 was
    measured once, untouched). Over- and under-routing to the web stay zero."""
    data = json.loads(path.read_text(encoding="utf-8"))
    cases = data["cases"]
    wrong = [(c["id"], c["text"], c["expect"], route(c)) for c in cases if route(c) != c["expect"]]
    print(f"{path.stem}: {len(cases) - len(wrong)}/{len(cases)}", wrong)
    web = {"world_fact", "time_dependent", "web_search", "mixed"}
    assert [c["id"] for c in cases if c["expect"] == "chat" and route(c) in web] == []
    assert [c["id"] for c in cases if c["expect"] in web and route(c) == "chat"] == []
    assert 1 - len(wrong) / len(cases) >= 0.95, wrong


FAILURES = Path(__file__).parents[1] / "fixtures" / "eval" / "web_routing_failures.json"


def test_recorded_failures_stay_fixed() -> None:
    """Cases added by scripts/self_improve.py: each was a real failure, now exact."""
    data = json.loads(FAILURES.read_text(encoding="utf-8"))
    assert all(c["expect"] in DATA["kinds"] for c in data["cases"])
    assert [(c["id"], route(c)) for c in data["cases"] if route(c) != c["expect"]] == []


def test_shared_evaluator_matches_this_test() -> None:
    from ezo_api.evals.routing import KINDS, evaluate_files, route_case

    assert tuple(DATA["kinds"]) == KINDS
    assert all(route_case(c) == route(c) for c in DATA["cases"])
    sets = evaluate_files([DATASET, *HELDOUT, FAILURES])["sets"]
    assert [s["name"] for s in sets] == [
        "web_routing_v1",
        "web_routing_heldout_v1",
        "web_routing_heldout_v2",
        "web_routing_failures",
    ]
    assert all(s["over_routed"] == [] and s["under_routed"] == [] for s in sets)


def test_district_overview_is_researched_but_location_uses_geocoding() -> None:
    assert route_web("Xatirchi tumani haqida").kind == "world_fact"
    assert route_web("Навоий вилояти ҳақида").kind == "world_fact"
    assert route_web("Nurota tumani qayerda joylashgan?", data_api=data_api).kind == "data_api"
