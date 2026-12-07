"""Remembered reviewer decisions. Rules: evaluation/DECISIONS.md.

Usage: uv run python -m evaluation.decisions_eval replay        # no model
       uv run python -m evaluation.decisions_eval run [--budget USD]
"""
import argparse
import gzip
import json
import re
import shutil
import tempfile
from pathlib import Path

from app.execution.changes import group
from app.execution.manifest import apply as raise_version
from app.execution.patch import read_files
from app.llm import price
from app.memory.experience_store import ExperienceStore
from evaluation import harness
from evaluation.harness import load, score

ROOT = Path(__file__).parent
OUT = ROOT / "results" / "eval-decisions"
DECISION = {"id": "94515c023f38", "text": "Failed before (ValidationError), now accepted", "field": ""}


def accepted(change: dict) -> bool:
    """Fixed before any result: input that used to be refused is now accepted, or JSON text is formatted differently."""
    return change["text"].startswith("Failed before (") or change["text"] == "JSON text is formatted differently"


def _edited(text: str, edit: dict) -> str | None:
    """The recorded edit applied the way the agent applies it."""
    if not edit.get("replacements"):
        return edit.get("content")
    for change in edit["replacements"]:
        pattern = r"\s+".join(map(re.escape, change["old"].split()))
        found = [change["old"]] if change["old"] in text else re.findall(pattern, text) if pattern else []
        if len(set(found)) == 1:
            text = text.replace(found[0], change["new"])
    return text


def rebuild(name: str, plans: list[dict], last: int) -> Path:
    """The workspace after the edits of attempts up to `last`."""
    root, spec, _ = load(name)
    workspace = Path(tempfile.mkdtemp()) / "workspace"
    shutil.copytree(root / "repo", workspace)
    for path, text in raise_version(read_files(workspace), spec).items():
        (workspace / path).write_text(text)
    for plan in (p for p in plans if p["attempt"] <= last):
        for edit in plan["edits"]:
            target = workspace / edit["path"]
            if text := _edited(target.read_text() if target.exists() else "", edit):
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text(text)
    return workspace


def replay() -> None:
    traces = sorted(ROOT.glob("results/*/traces/TraceLock*"))
    recorded = {}
    for path in ROOT.glob("results/*/results.jsonl"):
        for row in map(json.loads, path.read_text().splitlines()):
            recorded[(path.parent.name, row["config"].replace(" ", "_"), row.get("fixture") or row.get("repository", "").replace("/", "__"), row["rep"])] = row
    stops = []
    for path in traces:
        config, name, rep = path.name.removesuffix(".jsonl.gz").split("--")
        events = [json.loads(line) for line in gzip.open(path, "rt") if line.strip()]
        plans = [e for e in events if e["event"] == "plan"]
        for check in (e for e in events if e["event"] == "verify"):
            changes = group(check["drift"])
            later = [p for p in plans if p["attempt"] > check["attempt"]]
            if check["tests_passed"] and changes and all(map(accepted, changes)):
                if later:
                    early, final = score(name, rebuild(name, plans, check["attempt"])), score(name, rebuild(name, plans, 99))
                    row = recorded[(path.parent.parent.name, config, name, int(rep))]
                    stops.append({"run": str(path.relative_to(ROOT)), "stop_after": check["attempt"], "attempts_saved": len(later),
                                  "usd_saved": round(sum(price(p["usage"]) for p in later), 4), "usd_run": row["cost_usd"],
                                  "hidden_early": early["hidden_passed"], "hidden_final": final["hidden_passed"], "hidden_total": final["hidden_total"],
                                  "rebuild_matches": final["hidden_passed"] == row["hidden_passed"]})
                    print(stops[-1], flush=True)
                break
    OUT.mkdir(parents=True, exist_ok=True)
    summary = {"runs": len(traces), "would_ask_early": len(stops), "attempts_saved": sum(s["attempts_saved"] for s in stops),
               "usd_saved": round(sum(s["usd_saved"] for s in stops), 3), "usd_of_these_runs": round(sum(s["usd_run"] for s in stops), 3),
               "fewer_hidden_tests": sum(s["hidden_early"] < s["hidden_final"] for s in stops), "rebuilds_match": all(s["rebuild_matches"] for s in stops)}
    (OUT / "replay.json").write_text(json.dumps({"summary": summary, "stops": stops}, indent=1))
    print(summary)


def run(budget: float) -> None:
    harness.budget = budget
    for rep in range(2):
        for label, decided in (("with_decision", True), ("empty_memory", False)):
            memory = ExperienceStore(Path(tempfile.mkdtemp()) / "memory.db")
            if decided:
                spec = load("pydantic_02_bookings")[1]
                memory.decide(spec, "pydantic_02_bookings", [DECISION], "accept")
            out = OUT / label
            out.mkdir(parents=True, exist_ok=True)
            row = harness.run_one("TraceLock", "pydantic_11_recipes", rep, out, memory)
            print(label, rep, {k: row.get(k) for k in ("attempts", "claimed", "hidden_passed", "hidden_total", "cost_usd")}, f"spent {harness.spent:.3f}", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("step", choices=("replay", "run"))
    parser.add_argument("--budget", type=float, default=0.13)
    args = parser.parse_args()
    replay() if args.step == "replay" else run(args.budget)
