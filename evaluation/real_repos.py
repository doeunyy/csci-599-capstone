"""Find real repositories that maintainers migrated, following evaluation/REAL_REPOS.md. No model is involved.

Usage: uv run python -m evaluation.real_repos      (needs the GitHub CLI, signed in)
Writes evaluation/real_repos.json. Code is downloaded to data-real/ and never committed.
"""
import ast
import hashlib
import json
import re
import subprocess
import sys
import time
from pathlib import Path

import httpx

from app.execution.manifest import upgrade
from app.execution.sandbox_client import environment
from app.importer import _text_files, requirements
from runner import sandbox_runner as sandbox

ROOT = Path(__file__).parent
CACHE = ROOT.parent / "data-real"
STARS = ["10..30", "31..80", "81..200", "201..600", "601..3000"]
MANIFEST_FILES = ["pyproject.toml", "setup.py", "setup.cfg", "requirements.txt"]
LICENSES = {"mit", "apache-2.0", "bsd-3-clause", "bsd-2-clause"}
EXCLUDED = {"developmentseed/geojson-pydantic"}
WANTED, VISIBLE_SHARE = 5, 4  # one test function in four stays visible
OLD, NEW = "1.10.27", "2.14.4"


class Rejected(Exception):
    pass


def gh(*args: str):
    out = subprocess.run(["gh", "api", *args], capture_output=True, text=True)
    if out.returncode:
        raise Rejected(out.stderr.strip()[:120])
    return json.loads(out.stdout)


def candidates() -> list[str]:
    saved = CACHE / "repositories.json"  # search once; GitHub limits it strictly
    if saved.exists():
        return json.loads(saved.read_text())
    found = set()
    for license_key in sorted(LICENSES):
        for stars in STARS:
            for page in (1, 2):
                query = f"pydantic language:python license:{license_key} stars:{stars} created:<2023-06-01 pushed:>2023-07-01"
                try:
                    items = gh("-X", "GET", "search/repositories", "-f", f"q={query}", "-f", "per_page=100", "-f", f"page={page}")["items"]
                except Rejected as exc:
                    print("search paused:", exc, file=sys.stderr, flush=True)
                    time.sleep(300)  # GitHub asks clients to wait a few minutes
                    items = []
                found |= {item["full_name"] for item in items if not item["fork"] and item["size"] < 60_000}
                time.sleep(6)
                if len(items) < 100:
                    break
    ordered = sorted(found - EXCLUDED, key=lambda name: hashlib.sha256(name.encode()).hexdigest())
    CACHE.mkdir(exist_ok=True)
    saved.write_text(json.dumps(ordered))
    return ordered


def limited(repo: str, sha: str, path: str) -> bool:
    response = httpx.get(f"https://raw.githubusercontent.com/{repo}/{sha}/{path}", timeout=30)
    return response.status_code == 200 and bool(upgrade({path: response.text}, "pydantic", NEW))


def migration(repo: str) -> tuple[str, str]:
    """(before, after): the change that removed the limit to Pydantic 1, as a whole pull request when there was one."""
    for path in MANIFEST_FILES:
        commits = gh("-X", "GET", f"repos/{repo}/commits", "-f", f"path={path}", "-f", "since=2023-06-01T00:00:00Z",
                     "-f", "until=2025-06-01T00:00:00Z", "-f", "per_page=100")[::-1]
        if not commits or limited(repo, commits[-1]["sha"], path):
            continue
        # Newest first: the change we want is the one right after the last revision that still had the limit.
        states = [c["parents"][0]["sha"] for c in commits[:1] if c["parents"]] + [c["sha"] for c in commits]
        offset = len(states) - len(commits)
        last = next((i for i in range(len(states) - 1, -1, -1) if limited(repo, states[i], path)), None)
        if last is None:
            continue
        change = commits[last + 1 - offset]
        pulls = [p for p in gh(f"repos/{repo}/commits/{change['sha']}/pulls") if p["merged_at"] and p["merge_commit_sha"]]
        if pulls:
            merged = gh(f"repos/{repo}/commits/{pulls[0]['merge_commit_sha']}")
            return merged["parents"][0]["sha"], merged["sha"]
        return change["parents"][0]["sha"], change["sha"]
    raise Rejected("no change from Pydantic 1 to 2 in its manifest history")


def download(repo: str, sha: str) -> dict[str, str]:
    saved = CACHE / "text" / repo.replace("/", "__") / f"{sha}.json"
    if not saved.exists():
        response = httpx.get(f"https://codeload.github.com/{repo}/tar.gz/{sha}", timeout=120)
        response.raise_for_status()
        if len(response.content) > 30_000_000:
            raise Rejected("too large")
        saved.parent.mkdir(parents=True, exist_ok=True)
        saved.write_text(json.dumps(_text_files(response.content)))
    return json.loads(saved.read_text())


def test_functions(text: str):
    """(name, first line, last line, class node or None) of every test function."""
    for node in ast.parse(text).body:
        owner = node if isinstance(node, ast.ClassDef) else None
        for item in (node.body if owner else [node]):
            if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)) and item.name.startswith("test"):
                yield item.name, min([item.lineno, *(d.lineno for d in item.decorator_list)]), item.end_lineno, owner


def keep_tests(files: dict[str, str], keep) -> dict[str, str]:
    """The files under tests/ with only the test functions for which keep(path, name) holds."""
    out = {}
    for path, text in files.items():
        if not path.startswith("tests/"):
            continue
        if path.endswith(".py"):
            lines = text.splitlines()
            for name, start, end, owner in reversed(list(test_functions(text))):
                if not keep(path, name):
                    lines[start - 1:end] = [" " * (owner.body[0].col_offset) + "pass"] if owner else []
            text = "\n".join(lines) + "\n"
        out[path] = text
    return out


def visible(path: str, name: str) -> bool:
    return int(hashlib.sha256(f"{path}::{name}".encode()).hexdigest(), 16) % VISIBLE_SHARE == 0


def code(files: dict[str, str]) -> dict[str, str]:
    return {p: t for p, t in files.items() if not p.startswith("tests/")}


def counts(result: dict) -> tuple[int, int]:
    last = result["output"].strip().rsplit("\n", 1)[-1]
    number = {k: int(n) for n, k in re.findall(r"(\d+) (passed|failed|error)", last)}
    return number.get("passed", 0), number.get("failed", 0) + number.get("error", 0)


def graded_tests(before: dict[str, str], after: dict[str, str], result: dict) -> dict[str, str]:
    """Maintainers' tests with the same name before and after that pass on their own migration (`result`)."""
    existed = {(p, n) for p, t in before.items() if p.startswith("tests/") and p.endswith(".py") for n, *_ in test_functions(t)}
    broken = set(re.findall(r"^(?:FAILED|ERROR) (tests/[^\s:]+)::(?:\w+::)?(\w+)", result["output"], re.M))
    return keep_tests(after, lambda p, n: (p, n) in existed and (p, n) not in broken)


def examine(repo: str) -> dict:
    """Return the project spec, or raise Rejected with the first condition that fails."""
    parent, sha = migration(repo)
    when = {sha: gh(f"repos/{repo}/commits/{sha}")["commit"]["committer"]["date"][:10]}
    before, after = download(repo, parent), download(repo, sha)
    if not upgrade(before, "pydantic", NEW) or upgrade(after, "pydantic", NEW):
        raise Rejected("commit does not remove the limit to Pydantic 1")
    packages = sorted({p.rsplit("/", 1)[0] + "/" for p in before if re.fullmatch(r"(src/)?[\w-]+/__init__\.py", p)
                       and p.split("/")[-2] not in {"tests", "test", "docs", "examples", "scripts", "benchmarks"}})
    if len(packages) != 1 or not any(p.startswith("tests/") for p in before):
        raise Rejected("needs one package and a tests folder")
    if sum(len(t) for p, t in before.items() if p.startswith(packages[0]) and p.endswith(".py")) > 150_000:
        raise Rejected("application too large")
    python = "3.11" if when[sha] < "2024" else "3.12"
    spec = {"name": repo.replace("/", "__").lower(), "repository": repo, "before": parent, "after": sha, "dependency": "pydantic",
            "from_version": OLD, "to_version": NEW, "editable": packages,
            "environment": {"python": python, "as_of": when[sha], "requirements": requirements(before)},
            "to_environment": {"requirements": requirements(after)}}
    old, new = environment(spec, "from_version"), environment(spec, "to_version")
    passed, failed = counts(sandbox.run_tests(old, before))
    if passed < 20 or failed > 0.1 * (passed + failed):
        raise Rejected(f"before: {passed} tests pass, {failed} fail")
    result = sandbox.run_tests(new, after)
    passed, failed = counts(result)
    if passed < 20 or failed > 0.1 * (passed + failed):
        raise Rejected(f"after: {passed} tests pass, {failed} fail")
    graded = graded_tests(before, after, result)
    passed, failed = counts(sandbox.run_tests(new, {**code(after), **graded}))
    if failed or passed < 20:
        raise Rejected(f"graded tests on the maintainers' code: {passed} pass, {failed} fail")
    spec["graded"] = passed
    passed, _ = counts(sandbox.run_tests(new, {**code(before), **graded}))
    if passed >= spec["graded"]:
        raise Rejected("a bare upgrade breaks nothing")
    spec["graded_after_bare_upgrade"] = passed
    calls = sandbox.record(old, {**code(before), **keep_tests(before, visible)})
    if len(calls) < 10:
        raise Rejected(f"only {len(calls)} calls can be recorded")
    spec["recorded_calls"] = len(calls)
    return spec


def main() -> None:
    found, log = [], []
    pool = candidates()
    print(len(pool), "candidates", flush=True)
    for repo in pool:
        try:
            found.append(examine(repo))
            reason = "accepted"
        except Exception as exc:
            reason = f"{'' if isinstance(exc, Rejected) else type(exc).__name__ + ': '}{exc}".replace("\n", " ")[:160]
        log.append({"repository": repo, "result": reason})
        print(f"{repo:50} {reason}", flush=True)
        (ROOT / "real_repos.json").write_text(json.dumps({"selected": found, "examined": log, "candidates": len(pool)}, indent=1) + "\n")
        if len(found) == WANTED:
            break


if __name__ == "__main__":
    main()
