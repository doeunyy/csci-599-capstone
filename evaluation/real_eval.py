"""Run the agents on the repositories selected by evaluation/real_repos.py. Rules: evaluation/REAL_REPOS.md.

Usage: uv run python -m evaluation.real_eval
"""
import gzip
import json
import statistics as st
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from app.agent.graph import Migration
from app.execution.manifest import upgrade
from app.execution.patch import read_files
from app.execution.sandbox_client import environment
from app.memory.experience_store import ExperienceStore
from evaluation.harness import PRICE_IN, PRICE_OUT, agent_hash
from evaluation.real_repos import code, counts, download, graded_tests, keep_tests, visible
from runner import sandbox_runner as sandbox

ROOT = Path(__file__).parent
OUT = ROOT / "results" / "real-repos"
REPEATS, BUDGET_USD = 3, 5.0
CONFIGS = {"B2 test-driven agent": {"fingerprint": False}, "TraceLock without memory": {}, "TraceLock": {}}
spent, lock = 0.0, threading.Lock()


def prepare(spec: dict) -> dict:
    """Project folder with few visible tests, plus the maintainers' tests that grade the result."""
    before, after = download(spec["repository"], spec["before"]), download(spec["repository"], spec["after"])
    folder = Path(tempfile.mkdtemp()) / "repo"
    for path, text in {**code(before), **keep_tests(before, visible)}.items():
        (folder / path).parent.mkdir(parents=True, exist_ok=True)
        (folder / path).write_text(text)
    new = environment(spec, "to_version")
    return {"spec": spec, "folder": folder, "graded": graded_tests(before, after, sandbox.run_tests(new, after)), "new": new}


def grade(project: dict, files: dict[str, str]) -> int:
    return counts(sandbox.run_tests(project["new"], {**code(files), **project["graded"]}))[0]


def run_one(config: str, project: dict, rep: int, memory: ExperienceStore | None = None) -> None:
    global spent
    spec = project["spec"]
    row = {"config": config, "repository": spec["repository"], "rep": rep, "agent": agent_hash(), "graded": spec["graded"], "error": None}
    with lock:
        if spent >= BUDGET_USD:
            print(f"{config:26} {spec['repository']:40} rep {rep} NOT RUN: budget reached", flush=True)
            return
    work = Path(tempfile.mkdtemp())
    run_dir = work / f"{spec['name']}-{rep}"
    run_dir.mkdir()
    started, usages = time.time(), []
    try:
        row["status"] = Migration(project["folder"], spec, [], run_dir, memory, **CONFIGS[config]).run(work / "checkpoints.db")
        row["passed"] = grade(project, read_files(run_dir / "workspace"))
        if memory and row["status"] == "awaiting_approval":
            memory.set_review(run_dir.name, "approved")  # stands in for the human reviewer
    except Exception as exc:
        row["error"] = f"{type(exc).__name__}: {exc}"[:300]
    row["seconds"] = round(time.time() - started, 1)
    trace = (run_dir / "trace.jsonl").read_text() if (run_dir / "trace.jsonl").exists() else ""
    for event in map(json.loads, trace.splitlines()):
        usages += [event["usage"]] if event["event"] == "plan" else event["usage"] if event["event"] == "inspected" else []
        row["attempts"] = row.get("attempts", 0) + (event["event"] == "plan")
        if event["event"] == "verify" and event["attempt"]:
            row["first_differences"] = row.get("first_differences", len(event["drift"]))
            row["warnings"] = len(event["warnings"])
    row["cost_usd"] = round(sum(u["input_tokens"] * PRICE_IN + u["output_tokens"] * PRICE_OUT for u in usages), 5)
    (OUT / "traces" / f"{config.replace(' ', '_')}--{spec['name']}--{rep}.jsonl.gz").write_bytes(gzip.compress(trace.encode()))
    with lock:
        spent += row["cost_usd"]
        with (OUT / "results.jsonl").open("a") as f:
            f.write(json.dumps(row) + "\n")
        print(f"{config:26} {spec['repository']:40} rep {rep} {row.get('status')} graded {row.get('passed')}/{spec['graded']} "
              f"${row['cost_usd']:.3f} total ${spent:.2f} {row['error'] or ''}", flush=True)


def with_memory(projects: list[dict], rep: int) -> None:
    store = ExperienceStore(Path(tempfile.mkdtemp()) / "memory.db")
    for project in projects:
        run_one("TraceLock", project, rep, store)


def summarize(specs: list[dict]) -> dict:
    rows = [json.loads(line) for line in (OUT / "results.jsonl").read_text().splitlines()]

    def describe(found: list[dict]) -> dict:
        share = [(r.get("passed") or 0) / r["graded"] for r in found]
        complete = [(r.get("passed") or 0) >= r["graded"] for r in found]
        claimed = [c for r, c in zip(found, complete) if r.get("status") == "awaiting_approval"]
        return {"runs": len(found), "errors": sum(bool(r["error"]) for r in found),
                "mean_share_of_graded_tests": round(st.mean(share), 3), "runs_with_all_graded_tests": round(st.mean(complete), 3),
                "reported_success": len(claimed), "reported_success_but_tests_fail": sum(not c for c in claimed),
                "mean_cost_usd": round(st.mean(r["cost_usd"] for r in found), 4), "median_seconds": st.median(r["seconds"] for r in found),
                "mean_attempts": round(st.mean(r.get("attempts", 0) for r in found), 2)}

    summary = {"agent_versions": sorted({r["agent"] for r in rows}), "total_cost_usd": round(sum(r["cost_usd"] for r in rows), 2),
               "B0 upgrade only": {s["repository"]: f"{s['graded_after_bare_upgrade']}/{s['graded']}" for s in specs},
               "overall": {c: describe([r for r in rows if r["config"] == c]) for c in CONFIGS if any(r["config"] == c for r in rows)},
               "by_repository": {s["repository"]: {c: [r.get("passed") for r in rows if r["config"] == c and r["repository"] == s["repository"]]
                                                   for c in CONFIGS} | {"graded": s["graded"]} for s in specs}}
    (OUT / "summary.json").write_text(json.dumps(summary, indent=1) + "\n")
    return summary


def main() -> None:
    specs = json.loads((ROOT / "real_repos.json").read_text())["selected"]
    (OUT / "traces").mkdir(parents=True)  # never mix two evaluations
    projects = [prepare(s) for s in specs]
    for p in projects:  # the bare upgrade must reproduce the number recorded at selection
        bare = read_files(p["folder"])
        bare |= upgrade(bare, "pydantic", p["spec"]["to_version"])
        assert grade(p, bare) == p["spec"]["graded_after_bare_upgrade"], p["spec"]["repository"]
    for rep in range(REPEATS):  # one full round at a time, so a budget stop leaves every configuration with similar counts
        with ThreadPoolExecutor(4) as pool:
            jobs = [pool.submit(run_one, c, p, rep) for p in projects for c in ("B2 test-driven agent", "TraceLock without memory")]
            jobs.append(pool.submit(with_memory, projects, rep))
            for job in jobs:
                job.result()
    print(json.dumps(summarize(specs), indent=1))


if __name__ == "__main__":
    main()
