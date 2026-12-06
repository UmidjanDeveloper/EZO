"""Controlled self-improvement: failure case → branch/worktree → patch → isolated tests →
before/after evaluation → (optionally) a DRAFT pull request. Never a merge or a deploy.

    apps/api/.venv/bin/python scripts/self_improve.py case.json --patch fix.patch
    apps/api/.venv/bin/python scripts/self_improve.py case.json --patch fix.patch --open-draft-pr

`case.json` is one recorded failure (GET /api/admin/governance/improvements/failure-cases
returns the `case` objects): {"id", "kind": "routing", "text", "expect", "previous"?}.
The patch is written by a person or a coding agent; this script does not generate code.

What the script guarantees:
- The work happens in a new git worktree on a new `ezo-improve/...` branch; the
  current checkout and the base branch are never changed.
- The patch may only touch application code and tests. It may not touch the evaluation
  data or evaluator, CI, deploy files, migrations or anything that looks like a secret.
- Tests and evaluations run with an empty environment (no API keys, no database URL,
  no tokens) and, where the OS allows, without network.
- The decision is deterministic: the failure must be fixed, no other labelled case may
  break, chat must not start going to the web, and the tests must pass. No model judges.
- A draft pull request is opened only with --open-draft-pr and only when the gate
  passes. Nothing here merges, enables auto-merge or deploys.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
API = Path("apps/api")
EVAL_DIR = API / "tests/fixtures/eval"
FAILURES_FILE = EVAL_DIR / "web_routing_failures.json"
EVAL_SETS = (
    "web_routing_v1.json",
    "web_routing_heldout_v1.json",
    "web_routing_heldout_v2.json",
    "web_routing_failures.json",
)
TESTS = (
    "tests/unit/test_web_routing_eval.py",
    "tests/unit/test_evidence_claims.py",
    "tests/integration/test_research_grounding.py",
)
MAX_PATCH_BYTES = 200_000
MAX_PATCH_FILES = 20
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

ALLOWED_PREFIXES = ("apps/api/src/ezo_api/", "apps/api/tests/")
FORBIDDEN_PREFIXES = (
    "apps/api/tests/fixtures/eval/",  # the patch may not edit what it is graded on
    "apps/api/src/ezo_api/evals/",
    "apps/api/tests/unit/test_web_routing_eval.py",
    "apps/api/migrations/",
    ".github/",
    "scripts/",
)
SECRET_LIKE = re.compile(r"(^|/)\.env|secret|credential|password|\.pem$|\.key$|\.p12$", re.I)


class Refused(Exception):
    """The run stops before anything is committed."""


# --- pure checks (unit tested) ------------------------------------------------------------


def validate_case(case: Any) -> dict[str, Any]:
    if not isinstance(case, dict):
        raise Refused("case.json must be one JSON object.")
    if case.get("kind", "routing") != "routing":
        raise Refused("Only routing failures have a deterministic evaluator so far.")
    text = case.get("text")
    if not isinstance(text, str) or not text.strip() or len(text) > 500:
        raise Refused("case.text must be 1-500 characters.")
    if case.get("expect") not in KINDS:
        raise Refused(f"case.expect must be one of {', '.join(KINDS)}.")
    case_id = str(case.get("id") or "")
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]{1,40}", case_id):
        raise Refused("case.id must be 2-41 lowercase letters, digits or dashes.")
    clean = {"id": case_id, "lang": str(case.get("lang") or "uz-latn"), "text": text.strip()}
    clean["expect"] = case["expect"]
    if isinstance(case.get("previous"), str) and case["previous"].strip():
        clean["previous"] = case["previous"].strip()
    return clean


def patch_paths(patch: str) -> list[str]:
    """Every path a unified git diff creates, changes, renames or deletes."""
    paths: list[str] = []
    for line in patch.splitlines():
        if line.startswith("diff --git "):
            parts = line.split(" ")
            paths += [p[2:] for p in parts[2:4] if p.startswith(("a/", "b/"))]
        elif line.startswith(("rename from ", "rename to ", "copy from ", "copy to ")):
            paths.append(line.split(" ", 2)[2])
        elif line.startswith(("--- ", "+++ ")):
            target = line[4:].split("\t")[0]
            if target != "/dev/null":
                paths.append(target[2:] if target.startswith(("a/", "b/")) else target)
    return sorted(set(paths))


def check_patch(patch: str) -> list[str]:
    """The files the patch touches, or Refused with every reason."""
    if not patch.strip():
        raise Refused("The patch is empty.")
    if len(patch.encode()) > MAX_PATCH_BYTES:
        raise Refused("The patch is larger than 200 KB.")
    if "GIT binary patch" in patch or "\nBinary files " in patch:
        raise Refused("Binary patches are not accepted.")
    paths = patch_paths(patch)
    if not paths:
        raise Refused("No file paths found: use a `git diff` patch.")
    if len(paths) > MAX_PATCH_FILES:
        raise Refused(f"The patch touches more than {MAX_PATCH_FILES} files.")
    problems = []
    for path in paths:
        if ".." in Path(path).parts or path.startswith("/"):
            problems.append(f"{path}: path escapes the repository")
        elif any(path.startswith(p) for p in FORBIDDEN_PREFIXES):
            problems.append(f"{path}: protected (evaluation, CI, deploy or migrations)")
        elif SECRET_LIKE.search(path):
            problems.append(f"{path}: looks like a secret or credentials file")
        elif not path.startswith(ALLOWED_PREFIXES):
            problems.append(f"{path}: outside application code and tests")
    if problems:
        raise Refused("Patch refused:\n  " + "\n  ".join(problems))
    return paths


@dataclass
class Decision:
    ready: bool
    reasons: list[str] = field(default_factory=list)
    fixed: bool = False
    regressions: dict[str, list[str]] = field(default_factory=dict)


def decide(case_id: str, before: dict[str, Any], after: dict[str, Any], tests_ok: bool) -> Decision:
    """Deterministic gate. Before/after are evaluate_files() results on the same sets."""
    b = {s["name"]: s for s in before["sets"]}
    a = {s["name"]: s for s in after["sets"]}
    decision = Decision(ready=False)
    failures = a.get("web_routing_failures")
    decision.fixed = failures is not None and case_id not in failures["wrong"]
    if not decision.fixed:
        decision.reasons.append(f"the failure case {case_id} still routes wrongly")
    if set(a) != set(b):
        decision.reasons.append("the evaluation sets differ between before and after")
    for name, result in a.items():
        old = b.get(name, {"wrong": [], "over_routed": [], "under_routed": []})
        new_wrong = sorted(set(result["wrong"]) - set(old["wrong"]))
        if new_wrong:
            decision.regressions[name] = new_wrong
        for key, label in (
            ("over_routed", "chat now sent to the web"),
            ("under_routed", "web questions now kept as chat"),
        ):
            added = sorted(set(result[key]) - set(old[key]))
            if added:
                decision.reasons.append(f"{name}: {label}: {', '.join(added)}")
    if decision.regressions:
        decision.reasons.append(
            "previously correct cases broke: "
            + "; ".join(f"{k}: {', '.join(v)}" for k, v in decision.regressions.items())
        )
    if not tests_ok:
        decision.reasons.append("the isolated tests failed")
    decision.ready = not decision.reasons
    return decision


def sandbox_env(worktree: Path, home: Path) -> dict[str, str]:
    """Nothing from the caller's environment except PATH: no keys, tokens or DB URLs."""
    return {
        "PATH": os.environ.get("PATH", "/usr/bin:/bin"),
        "HOME": str(home),
        "LANG": "C.UTF-8",
        "PYTHONPATH": str(worktree / API / "src"),
        "PYTHONDONTWRITEBYTECODE": "1",
        "EZO_ALEMBIC_SKIP_LOGGING": "1",
    }


def render_report(
    case: dict[str, Any],
    branch: str,
    paths: list[str],
    before: dict[str, Any],
    after: dict[str, Any],
    decision: Decision,
    isolation: str,
    tests_output: str,
) -> str:
    b = {s["name"]: s for s in before["sets"]}
    rows = [
        f"| {s['name']} | {b[s['name']]['correct']}/{s['total']} | {s['correct']}/{s['total']} |"
        for s in after["sets"]
        if s["name"] in b
    ]
    verdict = "READY FOR HUMAN REVIEW" if decision.ready else "REJECTED BY THE GATE"
    return "\n".join(
        [
            f"## Self-improvement run: {case['id']} — {verdict}",
            "",
            f"**Failure case:** `{case['text']}` should route as `{case['expect']}`.",
            f"**Branch:** `{branch}` (separate worktree; base branch untouched).",
            "**Files changed by the patch:** " + ", ".join(f"`{p}`" for p in paths),
            "",
            "### Before / after (deterministic routing evaluation, no model, no network)",
            "",
            "| Set | Before | After |",
            "|---|---|---|",
            *rows,
            "",
            f"- Failure fixed: {'yes' if decision.fixed else 'no'}",
            "- Regressions: "
            + (
                json.dumps(decision.regressions, ensure_ascii=False)
                if decision.regressions
                else "none"
            ),
            f"- Isolation: empty environment (no keys or database URLs); network: {isolation}",
            *(f"- Gate: {r}" for r in decision.reasons),
            "",
            "### Isolated test output (tail)",
            "",
            "```",
            tests_output[-3000:],
            "```",
            "",
            "Merging, deploying and any production change need the owner's explicit approval.",
            "This run did not merge, enable auto-merge or deploy anything.",
        ]
    )


# --- the run -------------------------------------------------------------------------------


GIT = shutil.which("git") or "/usr/bin/git"
GH = shutil.which("gh") or "/usr/bin/gh"


def _git(*args: str, cwd: Path = ROOT, check: bool = True) -> subprocess.CompletedProcess[str]:
    # Fixed executable, arguments built by this script (no shell).
    return subprocess.run(  # noqa: S603
        [GIT, *args], cwd=cwd, check=check, capture_output=True, text=True
    )


def _network_prefix() -> tuple[list[str], str]:
    unshare = shutil.which("unshare")
    if unshare:
        for prefix in ([unshare, "--net"], [unshare, "--net", "--map-root-user"]):
            probe = subprocess.run([*prefix, "true"], capture_output=True)  # noqa: S603
            if probe.returncode == 0:
                return prefix, "isolated (no network namespace access)"
    return [], "NOT isolated (unshare unavailable): the tests still use only fakes"


def _sandboxed(
    cmd: list[str], worktree: Path, home: Path, prefix: list[str]
) -> subprocess.CompletedProcess[str]:
    return subprocess.run(  # noqa: S603
        [*prefix, *cmd],
        cwd=worktree / API,
        env=sandbox_env(worktree, home),
        capture_output=True,
        text=True,
        timeout=900,
    )


EVAL_SNIPPET = (
    "import json, sys\n"
    "from pathlib import Path\n"
    "import ezo_api\n"
    "assert str(Path(ezo_api.__file__).resolve()).startswith(sys.argv[1]), ezo_api.__file__\n"
    "from ezo_api.evals.routing import evaluate_files\n"
    "print(json.dumps(evaluate_files([Path(p) for p in sys.argv[2:]])))\n"
)


def _evaluate(worktree: Path, home: Path, prefix: list[str], evaluator: Path) -> dict[str, Any]:
    # The labelled sets are copied out before the patch and the evaluator module is a
    # protected path, so the patch cannot change how it is graded.
    sets = [str(evaluator / name) for name in EVAL_SETS]
    run = _sandboxed(
        [sys.executable, "-c", EVAL_SNIPPET, str(worktree.resolve()), *sets], worktree, home, prefix
    )
    if run.returncode != 0:
        raise Refused("The evaluation failed to run:\n" + run.stderr[-2000:])
    result: dict[str, Any] = json.loads(run.stdout.strip().splitlines()[-1])
    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("case", type=Path)
    parser.add_argument("--patch", type=Path, required=True)
    parser.add_argument("--base", default="HEAD")
    parser.add_argument("--out", type=Path, default=None, help="where the report is written")
    parser.add_argument(
        "--open-draft-pr", action="store_true", help="push the branch and open a DRAFT PR"
    )
    parser.add_argument("--repo", default="UmidjanDeveloper/EZO")
    parser.add_argument("--pr-base", default="claude/gifted-goodall-bpf01s")
    parser.add_argument("--keep", action="store_true", help="keep the worktree after the run")
    args = parser.parse_args(argv)

    try:
        case = validate_case(json.loads(args.case.read_text(encoding="utf-8")))
        patch = args.patch.read_text(encoding="utf-8")
        paths = check_patch(patch)
    except (Refused, OSError, json.JSONDecodeError) as exc:
        print(f"REFUSED: {exc}", file=sys.stderr)
        return 2

    stamp = time.strftime("%Y%m%d%H%M%S")
    branch = f"ezo-improve/{case['id']}-{stamp}"
    scratch = Path(tempfile.mkdtemp(prefix="ezo-improve-"))
    worktree, home, evaluator = scratch / "worktree", scratch / "home", scratch / "eval"
    home.mkdir()
    out = args.out or scratch
    out.mkdir(parents=True, exist_ok=True)
    prefix, isolation = _network_prefix()
    _git("worktree", "add", "-q", "-b", branch, str(worktree), args.base)
    ready = False
    try:
        # 1. the failure becomes a permanent regression case (script-owned, not the patch's)
        failures_path = worktree / FAILURES_FILE
        failures: dict[str, Any] = (
            json.loads(failures_path.read_text(encoding="utf-8"))
            if failures_path.exists()
            else {"name": "web_routing_failures", "version": "1", "cases": []}
        )
        if any(c["id"] == case["id"] for c in failures["cases"]):
            raise Refused(f"A failure case with id {case['id']} already exists.")
        failures["cases"].append(case)
        failures_path.write_text(
            json.dumps(failures, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
        shutil.copytree(worktree / EVAL_DIR, evaluator)

        # 2. before: base code, with the new case
        before = _evaluate(worktree, home, prefix, evaluator)

        # 3. the patch
        patch_file = scratch / "change.patch"
        patch_file.write_text(patch, encoding="utf-8")
        check = _git("apply", "--check", str(patch_file), cwd=worktree, check=False)
        if check.returncode != 0:
            raise Refused("The patch does not apply to the base:\n" + check.stderr[-2000:])
        _git("apply", str(patch_file), cwd=worktree)

        # 4. after + isolated tests
        after = _evaluate(worktree, home, prefix, evaluator)
        touched_tests = [
            p.removeprefix("apps/api/")
            for p in paths
            if p.startswith("apps/api/tests/") and p.endswith(".py")
        ]
        tests = _sandboxed(
            [
                sys.executable,
                "-m",
                "pytest",
                "-q",
                "-p",
                "no:cacheprovider",
                *TESTS,
                *touched_tests,
            ],
            worktree,
            home,
            prefix,
        )
        decision = decide(case["id"], before, after, tests.returncode == 0)
        report = render_report(
            case, branch, paths, before, after, decision, isolation, tests.stdout + tests.stderr
        )
        (out / "report.md").write_text(report + "\n", encoding="utf-8")
        (out / "metrics.json").write_text(
            json.dumps({"before": before, "after": after, "ready": decision.ready}, indent=2)
            + "\n",
            encoding="utf-8",
        )
        print(report)

        if not decision.ready:
            return 1
        ready = True
        _git("add", "-A", cwd=worktree)
        _git(
            "-c",
            "user.name=EZO self-improvement",
            "-c",
            "user.email=ezo-improve@localhost",
            "commit",
            "-q",
            "-m",
            f"Fix routing failure {case['id']} (self-improvement draft)\n\n{case['text']}",
            cwd=worktree,
        )
        if not args.open_draft_pr:
            print(f"\nBranch {branch} is ready locally. Nothing was pushed.")
            return 0
        _git("push", "-q", "-u", "origin", branch, cwd=worktree)
        body = report + "\n\nOpened as a DRAFT by scripts/self_improve.py. Review before merging."
        pr = subprocess.run(  # noqa: S603
            [
                GH,
                "api",
                f"repos/{args.repo}/pulls",
                "-f",
                f"title=Self-improvement draft: {case['id']}",
                "-f",
                f"head={branch}",
                "-f",
                f"base={args.pr_base}",
                "-f",
                f"body={body}",
                "-F",
                "draft=true",
                "--jq",
                ".html_url",
            ],
            capture_output=True,
            text=True,
        )
        print(pr.stdout.strip() or pr.stderr.strip())
        return 0 if pr.returncode == 0 else 1
    except Refused as exc:
        print(f"REFUSED: {exc}", file=sys.stderr)
        return 2
    finally:
        if not args.keep:
            _git("worktree", "remove", "--force", str(worktree), check=False)
            if not ready:  # a refused or rejected run leaves no branch behind
                _git("branch", "-D", branch, check=False)


if __name__ == "__main__":
    raise SystemExit(main())
