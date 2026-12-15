"""A request with independent parts: specialists side by side, figures checked."""

from ezo_api.tools.web_search import WebResult
from tests.fakes import FakeProvider, FakeWebSearch
from tests.integration.helpers import stream_chat
from tests.integration.test_research import _client

QUESTION = (
    "Internetdan qidir: O'zbekistonda so'nggi inflyatsiya qancha? "
    "Shuningdek, muddati o'tgan murojaatlar qancha?"
)


async def test_two_specialists_answer_one_request_and_figures_are_checked(
    database_url: str,
) -> None:
    provider = FakeProvider(
        name="anthropic",
        replies=[
            '{"queries": ["inflyatsiya 2026"], "recent": true}',
            "## Inflyatsiya\nYillik inflyatsiya 8,9% [1].\n## Murojaatlar\n"
            "Muddati o'tgan murojaat yo'q. Ishsizlik esa 12,4%.",
        ],
    )
    search = FakeWebSearch(
        results=[WebResult("Statistika", "https://stat.uz/uz/i", "8.9%", "2026-10-05", "fake")]
    )
    app, client = await _client(database_url, {"anthropic": provider}, search)
    async with client:
        events = await stream_chat(client, message=QUESTION)
        system = provider.requests[-1].system or ""
        assert "This request has 2 separate parts" in system
        assert "Sources by part: Part 1 → [1]" in system
        assert "[Part 2: muddati o'tgan murojaatlar qancha]" in system

        message = events[-1][1]["message"]
        verification = message["metadata"]["verification"]
        assert [(p["agent"], p["ok"]) for p in verification["parts"]] == [
            ("research", True),
            ("chancery", True),
        ]
        assert verification["facts"] == {"checked": 2, "supported": 1, "unsupported": ["12,4%"]}

        run = (await client.get(f"/api/agent-runs/{message['agent_run_id']}")).json()
        steps = {s["name"]: s["summary"] for s in run["steps"]}
        assert "parts=research,chancery" in steps["select_agent"]
        assert steps["fact_check"].startswith("checked=2 supported=1")
    await app.state.services.db.dispose()


async def test_a_single_question_keeps_one_agent_and_no_plan(database_url: str) -> None:
    provider = FakeProvider(
        name="anthropic", replies=['{"queries": ["inflyatsiya"]}', "Inflyatsiya 8,9% [1]."]
    )
    search = FakeWebSearch(
        results=[WebResult("Statistika", "https://stat.uz/uz/i", "8.9%", "2026-10-05", "fake")]
    )
    app, client = await _client(database_url, {"anthropic": provider}, search)
    async with client:
        events = await stream_chat(client, message="Internetdan qidir: inflyatsiya qancha?")
        verification = events[-1][1]["message"]["metadata"]["verification"]
        assert "parts" not in verification
        assert verification["facts"] == {"checked": 1, "supported": 1, "unsupported": []}
    await app.state.services.db.dispose()
