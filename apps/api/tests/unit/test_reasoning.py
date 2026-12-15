import asyncio

import pytest

from ezo_api.agents.base import Agent, AgentPlan, AgentTurn, GatherContext, Gathered
from ezo_api.agents.catalog import AGENTS
from ezo_api.core.intent import Intent, IntentResult
from ezo_api.knowledge.retrieval.sources import SourceRef
from ezo_api.reasoning import composite
from ezo_api.reasoning.decompose import Part, split
from ezo_api.reasoning.verify import check_reply, conflicts, figures


def intents(text: str) -> list[str]:
    return [p.intent.value for p in split(text)]


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        (
            "Mehnat kodeksining 4-moddasini tushuntir va Xatirchidagi ishsizlik haqida "
            "internetdan so'nggi ma'lumot top",
            ["legal_research", "research"],
        ),
        (
            "Prezidentning yangi qarorlarini ko'rsat. "
            "Shuningdek, muddati o'tgan murojaatlar qancha?",
            ["decisions", "chancery"],
        ),
        (
            "Find the latest news about Uzbekistan cotton exports and explain the Labour Code "
            "article 4",
            ["research", "legal_research"],
        ),
    ],
)
def test_independent_parts_go_to_their_specialists(text: str, expected: list[str]) -> None:
    assert intents(text) == expected


@pytest.mark.parametrize(
    "text",
    [
        "Xatirchi aholisi va maydoni qancha?",  # one research question with two facts
        "Salom, qalaysan?",
        "Kitob va daftar olib ber",
        # A presentation creates a file: never run beside other agents.
        "Taqdimot tayyorla. Internetdan inflyatsiya haqida ma'lumot top",
    ],
)
def test_one_job_stays_with_one_agent(text: str) -> None:
    assert split(text) == []


def test_a_short_opening_clause_joins_the_next_part() -> None:
    parts = split(
        "Iltimos. Mehnat kodeksi 4-moddasini tushuntir. Muddati o'tgan murojaatlar qancha?"
    )
    assert parts[0].question.startswith("Iltimos, Mehnat kodeksi")


def test_numbers_are_read_in_every_local_format() -> None:
    found = {f.text: f.values for f in figures("8,9 foiz; 1 234,5 so'm; 1,234 ta; 12.5%")}
    assert found["8,9 foiz"] == (8.9,)
    assert found["1 234,5"] == (1234.5,)
    assert set(found["1,234"]) == {1.234, 1234.0}
    assert found["12.5%"] == (12.5,)


def _gathered(*excerpts: str, notes: tuple[str, ...] = ()) -> Gathered:
    g = Gathered()
    g.sources = [SourceRef("web_page", f"s{i}", e, "web") for i, e in enumerate(excerpts)]
    g.notes = list(notes)
    return g


def test_reply_figures_are_checked_against_what_was_read() -> None:
    gathered = _gathered(
        "Yillik inflyatsiya 8,9 foizni tashkil etdi.", notes=("Murojaatlar: 1 250",)
    )
    report = check_reply(
        "2026 yilda inflyatsiya 8.9% [1], murojaatlar 1 250 ta, ishsizlik 12,4%. "
        "Mehnat kodeksining 4-moddasi.",
        gathered,
    )
    assert report is not None
    assert report.as_dict() == {"checked": 3, "supported": 2, "unsupported": ["12,4%"]}


def test_rounding_counts_as_the_same_figure_but_nothing_without_evidence() -> None:
    rounded = check_reply("Aholi 182 100 kishi.", _gathered("aholisi 182 057 kishi"))
    assert rounded is not None and rounded.supported == 1
    assert check_reply("Inflyatsiya 8,9%.", Gathered()) is None
    assert check_reply("Salom!", _gathered("8,9%")) is None


def _page(n: int, url: str, passage: str, **extra: object) -> SourceRef:
    source = SourceRef("web_page", url, passage, "web", url=url, n=n)
    source.extra.update({"supports": [0], "support_passage": passage, **extra})
    return source


def test_disagreeing_independent_sources_are_reported() -> None:
    found = conflicts(
        [
            _page(1, "https://stat.uz/a", "Ishsizlik darajasi 5,8 foiz."),
            _page(2, "https://kun.uz/b", "Ishsizlik 7,1% ga yetdi."),
            _page(
                3, "https://copy.uz/c", "Ishsizlik 9% ga yetdi.", duplicate_of="https://kun.uz/b"
            ),
        ],
        ["Ishsizlik qancha?"],
    )
    assert len(found) == 1
    assert [r["n"] for r in found[0].as_dict()["readings"]] == [1, 2]
    assert "CONFLICTING FIGURES" in found[0].note() and "Never average" in found[0].note()


def test_agreeing_or_single_site_sources_are_not_conflicts() -> None:
    same = [
        _page(1, "https://stat.uz/a", "Ishsizlik 5,8 foiz."),
        _page(2, "https://kun.uz/b", "Ishsizlik 5.8%."),
    ]
    one_site = [
        _page(1, "https://stat.uz/a", "Ishsizlik 5,8 foiz."),
        _page(2, "https://stat.uz/b", "Ishsizlik 7%."),
    ]
    assert conflicts(same, ["q"]) == [] and conflicts(one_site, ["q"]) == []


class _Fake(Agent):
    def __init__(self, intent: Intent, found: Gathered | None, delay: float = 0.0) -> None:
        self.spec = AGENTS[intent]
        self.found = found
        self.delay = delay
        self.texts: list[str] = []

    def plan(self, turn: AgentTurn) -> AgentPlan:
        return AgentPlan(
            self.spec.route, self.spec.context_mode, f"rules of {self.spec.key}", ("x",)
        )

    async def gather(self, ctx: GatherContext) -> Gathered:
        self.texts.append(ctx.turn.text)
        await asyncio.sleep(self.delay)
        if self.found is None:
            raise RuntimeError("down")
        return self.found


def _ctx() -> GatherContext:
    turn = AgentTurn(
        "whole", "uz", IntentResult(Intent.RESEARCH, 1, (), {}), AGENTS[Intent.RESEARCH]
    )
    return GatherContext(turn, tools=type("T", (), {"on_activity": None, "session": None})())  # type: ignore[arg-type]


async def test_specialists_gather_side_by_side_and_one_failure_is_contained() -> None:
    legal = _Fake(Intent.LEGAL_RESEARCH, _gathered("4-modda matni"), delay=0.2)
    research = _Fake(Intent.RESEARCH, _gathered("8,9%"), delay=0.2)
    chancery = _Fake(Intent.CHANCERY, None)
    agent = composite.CompositeAgent(
        research,
        [
            (Part("Kodeks 4-modda", Intent.LEGAL_RESEARCH), legal),
            (Part("Inflyatsiya", Intent.RESEARCH), research),
            (Part("Murojaatlar", Intent.CHANCERY), chancery),
        ],
    )
    loop = asyncio.get_running_loop()
    started = loop.time()
    merged = await agent.gather(_ctx())
    assert loop.time() - started < 0.35  # in parallel, not 0.4 s one after another
    assert legal.texts == ["Kodeks 4-modda"] and research.texts == ["Inflyatsiya"]
    assert [s.extra["part"] for s in merged.sources] == [1, 2]
    assert any(n.startswith("[Part 3]") and "could not finish" in n for n in merged.notes)
    outline = agent.outline()
    assert [o["ok"] for o in outline] == [True, True, False] and outline[2][
        "error"
    ] == "RuntimeError"

    for i, source in enumerate(merged.sources, 1):
        source.n = i
    assert composite.part_map_note(merged.sources) == (
        "Sources by part: Part 1 → [1]; Part 2 → [2]. A part with no sources listed has no "
        "gathered evidence."
    )
    plan = agent.plan(_ctx().turn)
    assert (
        "3 separate parts" in plan.instructions and "rules of legal_research" in plan.instructions
    )


async def test_a_slow_specialist_times_out_without_holding_the_answer() -> None:
    slow = _Fake(Intent.LEGAL_RESEARCH, _gathered("x"), delay=5)
    fast = _Fake(Intent.RESEARCH, _gathered("y"))
    agent = composite.CompositeAgent(
        fast,
        [(Part("a", Intent.LEGAL_RESEARCH), slow), (Part("b", Intent.RESEARCH), fast)],
        part_seconds=0.1,
    )
    merged = await agent.gather(_ctx())
    assert [o["error"] for o in agent.outline() if not o["ok"]] == ["timeout"]
    assert len(merged.sources) == 1


def test_build_needs_two_working_distinct_specialists() -> None:
    research = _Fake(Intent.RESEARCH, Gathered())
    lookup = {Intent.RESEARCH: research}.get
    parts = [Part("a", Intent.RESEARCH), Part("b", Intent.LEGAL_RESEARCH)]
    assert composite.build(research, parts, lookup) is None


def test_percentages_require_percentage_evidence() -> None:
    report = check_reply("120% va 450 ta", _gathered("120 ta, 450 foiz"))
    assert report and report.unsupported == ["120%", "450"]
