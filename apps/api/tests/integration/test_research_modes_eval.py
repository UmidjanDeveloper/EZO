"""Quick vs deep research, compared by metric on scripted scenarios (no network).

Deep reads more pages and may run more rounds; this checks whether that buys coverage on
these fixtures instead of assuming it. Numbers are fixture results, not live quality.
"""

from __future__ import annotations

import json
from collections import Counter

from ezo_api.main import create_app
from ezo_api.tools.web_search import WebResult
from tests.conftest import make_settings
from tests.fakes import FakeProvider, FakeWebSearch
from tests.integration.test_research_evidence import HOKIM, _fetcher
from tests.integration.test_research_grounding import _html, _run

POP = _html(
    "Xatirchi tumani",
    "Xatirchi tumani Navoiy viloyatida joylashgan. 2024-yil 1-yanvar holatiga ko'ra "
    "Xatirchi tumani aholisi 213 ming kishi. Xatirchi tumani maydoni 3730 kvadrat km. ",
)
COUNTRY = _html(
    "Stat", "O'zbekiston aholisi 2025-yilda 37 million kishi. Xatirchi tilga olinmagan. "
)
FILLER = _html("Xatirchi", "Xatirchi tumani go'zal joy. Xatirchi tumanida bog'lar ko'p. " * 5)
PAGES = {
    "xatirchi.navoiy.gov.uz": HOKIM,
    "stat.uz": COUNTRY,
    "kun.uz": FILLER,
    "daryo.uz": FILLER,
    "gazeta.uz": FILLER,
    "navoiy.uz": POP,
}


def _r(url: str) -> WebResult:
    return WebResult(url, url, "snippet", "2025-06-01", "fake")


SCENARIOS = [
    # (question, first-round results, results by query key)
    ("Xatirchi tumani hokimi kim?", ["https://xatirchi.navoiy.gov.uz/h"], {}),
    (
        "Xatirchi aholisi va maydoni qancha?",
        [
            "https://stat.uz/a",
            "https://kun.uz/a",
            "https://daryo.uz/a",
            "https://gazeta.uz/a",
            "https://navoiy.uz/xatirchi",
        ],
        {},
    ),
    (
        "Xatirchi aholisi qancha?",
        ["https://kun.uz/a", "https://daryo.uz/a"],
        {"site:gov.uz": ["https://navoiy.uz/xatirchi"]},
    ),
    ("Xatirchi aholisi qancha bo'ldi?", ["https://stat.uz/a"], {}),
]


async def _measure(database_url: str, mode: str) -> dict[str, float]:
    totals: Counter[str] = Counter()
    for question, first, by_query in SCENARIOS:
        provider = FakeProvider(name="anthropic", replies=["{}", "J."])
        search = FakeWebSearch(
            results=[_r(u) for u in first],
            by_query={k: [_r(u) for u in v] for k, v in by_query.items()},
        )
        app = create_app(
            make_settings(database_url, EZO_WEATHER_PLACE="Xatirchi", EZO_RESEARCH_MODE=mode),
            providers={"anthropic": provider},
            web_search=search,
            fetcher=_fetcher(PAGES, Counter()),
        )
        _, run = await _run(app, question)
        summary = next(c for c in run["tool_calls"] if c["tool"] == "assess_evidence")["summary"]
        parts = summary.split(" parts of the question answered")[0].rsplit(", ", 1)[-1]
        answered, total = (int(x) for x in parts.split("/"))
        totals["coverage"] += answered / total
        totals["sufficient"] += 1 if "stop: enough evidence" in summary else 0
        totals["pages"] += sum(1 for c in run["tool_calls"] if c["tool"] == "web_fetch")
        totals["queries"] += len(search.queries)
    n = len(SCENARIOS)
    return {k: round(v / n, 3) for k, v in totals.items()}


async def test_quick_and_deep_compared_by_metric(database_url: str) -> None:
    quick = await _measure(database_url, "quick")
    deep = await _measure(database_url, "deep")
    print("research modes (fixture):", json.dumps({"quick": quick, "deep": deep}))
    # Deep must not answer less of the question than quick on the same evidence...
    assert deep["coverage"] >= quick["coverage"]
    # ...and the country-only scenario stays unanswered in both modes.
    assert quick["coverage"] < 1 and deep["coverage"] < 1
