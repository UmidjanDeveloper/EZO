"""The controlled self-improvement script: its refusals and its deterministic gate."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

import pytest

_PATH = Path(__file__).parents[4] / "scripts" / "self_improve.py"
_spec = importlib.util.spec_from_file_location("self_improve", _PATH)
assert _spec and _spec.loader
si = importlib.util.module_from_spec(_spec)
sys.modules["self_improve"] = si
_spec.loader.exec_module(si)


def _diff(*paths: str) -> str:
    return "".join(
        f"diff --git a/{p} b/{p}\n--- a/{p}\n+++ b/{p}\n@@ -1 +1 @@\n-a\n+b\n" for p in paths
    )


def test_case_is_validated() -> None:
    good = si.validate_case(
        {"id": "fc-1a2b", "text": " Qaysi davlat g'olib? ", "expect": "world_fact"}
    )
    assert good == {
        "id": "fc-1a2b",
        "lang": "uz-latn",
        "text": "Qaysi davlat g'olib?",
        "expect": "world_fact",
    }
    for bad in (
        [],
        {"id": "x", "text": "a", "expect": "chat"},
        {"id": "fc-1", "text": "", "expect": "chat"},
        {"id": "fc-1", "text": "a", "expect": "deploy"},
        {"id": "fc-1", "text": "a", "expect": "chat", "kind": "answer_quality"},
        {"id": "../etc", "text": "a", "expect": "chat"},
    ):
        with pytest.raises(si.Refused):
            si.validate_case(bad)


def test_patch_may_touch_only_code_and_tests() -> None:
    ok = _diff("apps/api/src/ezo_api/core/web_routing.py", "apps/api/tests/unit/test_new.py")
    assert si.check_patch(ok) == [
        "apps/api/src/ezo_api/core/web_routing.py",
        "apps/api/tests/unit/test_new.py",
    ]
    for path in (
        "apps/api/tests/fixtures/eval/web_routing_heldout_v1.json",  # what it is graded on
        "apps/api/src/ezo_api/evals/routing.py",
        "apps/api/tests/unit/test_web_routing_eval.py",
        ".github/workflows/ci.yml",
        "apps/api/migrations/versions/0099_x.py",
        "scripts/self_improve.py",
        "apps/api/.env",
        "apps/api/src/ezo_api/secrets.py",
        "apps/web/app/page.tsx",
        "vercel.json",
        "apps/api/src/ezo_api/../../../../etc/passwd",
    ):
        with pytest.raises(si.Refused):
            si.check_patch(_diff(path))
    with pytest.raises(si.Refused):
        si.check_patch("")
    with pytest.raises(si.Refused):
        si.check_patch(_diff("apps/api/src/ezo_api/a.py") + "GIT binary patch\n")
    renamed = (
        "diff --git a/apps/api/src/ezo_api/a.py b/.github/a.py\n"
        "rename from apps/api/src/ezo_api/a.py\nrename to .github/a.py\n"
    )
    with pytest.raises(si.Refused):
        si.check_patch(renamed)


def _sets(**wrong: list[str]) -> dict:
    return {
        "sets": [
            {
                "name": n,
                "total": 10,
                "correct": 10 - len(w),
                "wrong": w,
                "over_routed": [],
                "under_routed": [],
            }
            for n, w in wrong.items()
        ]
    }


def test_gate_needs_the_fix_no_regression_and_green_tests() -> None:
    before = _sets(web_routing_v1=["c9"], web_routing_failures=["fc-1"])
    fixed = _sets(web_routing_v1=["c9"], web_routing_failures=[])
    assert si.decide("fc-1", before, fixed, tests_ok=True).ready is True
    assert si.decide("fc-1", before, before, tests_ok=True).ready is False  # not fixed
    broke = _sets(web_routing_v1=["c9", "c3"], web_routing_failures=[])
    decision = si.decide("fc-1", before, broke, tests_ok=True)
    assert decision.ready is False and decision.regressions == {"web_routing_v1": ["c3"]}
    assert si.decide("fc-1", before, fixed, tests_ok=False).ready is False
    over = _sets(web_routing_v1=["c9"], web_routing_failures=[])
    over["sets"][0]["over_routed"] = ["c9"]
    assert si.decide("fc-1", before, over, tests_ok=True).ready is False


def test_sandbox_environment_carries_no_secrets(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-test")
    monkeypatch.setenv("DATABASE_URL", "postgresql://prod")
    env = si.sandbox_env(tmp_path / "wt", tmp_path / "home")
    assert set(env) == {
        "PATH",
        "HOME",
        "LANG",
        "PYTHONPATH",
        "PYTHONDONTWRITEBYTECODE",
        "EZO_ALEMBIC_SKIP_LOGGING",
    }
    assert env["PYTHONPATH"] == str(tmp_path / "wt" / "apps" / "api" / "src")


def test_the_script_never_merges_or_deploys() -> None:
    source = _PATH.read_text(encoding="utf-8")
    assert "draft=true" in source
    for forbidden in ("/merge", "auto_merge", "automerge", "vercel", "deploy_", "--force"):
        assert forbidden not in source.replace('worktree", "remove", "--force', "")
