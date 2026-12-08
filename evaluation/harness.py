"""Reproducible evaluation. Every run is recorded, including failures and errors.

Usage: uv run python -m evaluation.harness [--group NAME] [--configs NAME ...] [--reps N] [--out DIR]
"""
import argparse
import gzip
import hashlib
import json
import shutil
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from pathlib import Path

from app.agent.graph import Migration
from app.execution.fingerprint import compare
from app.execution.patch import read_files
from app.execution.sandbox_client import environment
from app.execution.variants import expand
from app.llm import PRICE_IN, PRICE_OUT
from app.memory.experience_store import ExperienceStore
from runner import sandbox_runner as sandbox

ROOT = Path(__file__).parent
FIXTURES = ROOT / "fixtures"
# These were used to develop the agent. They only give the memory its earlier experience.
DEVELOPMENT = [*sorted(p.name for p in FIXTURES.glob("pydantic_0[1-8]*")), "numpy_01_photos"]
HELD_OUT = sorted(p.name for p in FIXTURES.iterdir() if p.is_dir() and p.name not in DEVELOPMENT)

# B0 only upgrades the dependency. B1 asks the model once. B2 iterates on the repository's own tests, like an
# ordinary coding agent. The last two are TraceLock without and with its memory of earlier migrations.
CONFIGS = {
    "B0 upgrade only": None,
    "B1 single shot": {"max_attempts": 1, "fingerprint": False},
    "B2 test-driven agent": {"fingerprint": False},
    "TraceLock without memory": {},
    "TraceLock": {},
    "TraceLock, keeps error details": {"strict_errors": True},  # the reviewer asks for this before the run (evaluation/ERRORS.md)
}


budget, spent = 20.0, 0.0


def agent_hash() -> str:
    files = {p: p.read_bytes() for d in ("app", "runner") for p in sorted((ROOT.parent / d).rglob("*.py"))}
    return hashlib.sha256(b"".join(files.values())).hexdigest()[:12]


def load(name: str) -> tuple[Path, dict, list]:
    root = FIXTURES / name
    return root, json.loads((root / "fixture.json").read_text()), json.loads((root / "corpus.json").read_text())


def score(name: str, workspace: Path) -> dict:
    """Judge a finished workspace with tests the agent never saw, and with the fingerprint detector."""
    root, spec, corpus = load(name)
    old, new = environment(spec, "from_version"), environment(spec, "to_version")
    files, inputs, original = read_files(workspace), expand(corpus), read_files(root / "repo")
    visible = sandbox.run_tests(new, files)
    hidden = sandbox.run_tests(new, files, read_files(root / "hidden_tests"))
    baseline = sandbox.profile(old, original, inputs)
    stable = {k: v for k, v in sandbox.profile(old, original, inputs).items() if baseline.get(k) == v}
    total = sandbox.run_tests(old, original, read_files(root / "hidden_tests"))["passed"]
    return {
        "visible_pass": visible["ok"] and visible["passed"] > 0,
        "hidden_passed": hidden["passed"], "hidden_total": total, "hidden_pass": hidden["ok"] and hidden["passed"] == total,
        "drift_found": len(compare(stable, sandbox.profile(new, files, inputs))),
    }


def run_one(config: str, name: str, rep: int, out: Path, memory: ExperienceStore | None = None) -> dict:
    global spent
    if spent >= budget:
        print(f"{config:26} {name:22} rep {rep} NOT RUN: budget reached", flush=True)
        return {}
    root, spec, corpus = load(name)
    work = Path(tempfile.mkdtemp())
    row = {"config": config, "fixture": name, "rep": rep, "agent": agent_hash(), "error": None}
    started = time.time()
    try:
        if CONFIGS[config] is None:
            workspace = work / "workspace"
            shutil.copytree(root / "repo", workspace)
            req = workspace / "requirements.txt"
            req.write_text(req.read_text().replace(spec["from_version"], spec["to_version"]))
            row.update(claimed=None, attempts=0, input_tokens=0, output_tokens=0)
        else:
            run_dir = work / f"{name}-{rep}"
            run_dir.mkdir()
            status = Migration(root / "repo", spec, corpus, run_dir, memory, **CONFIGS[config]).run(work / "checkpoints.db")
            workspace = run_dir / "workspace"
            trace = (run_dir / "trace.jsonl").read_text()
            events = [json.loads(line) for line in trace.splitlines()]
            usages = [e["usage"] for e in events if e["event"] == "plan"] + [u for e in events if e["event"] == "inspected" for u in e["usage"]]
            verifies = [e for e in events if e["event"] == "verify" and e["attempt"]]
            row.update(
                claimed=status == "awaiting_approval", attempts=sum(e["event"] == "plan" for e in events),
                input_tokens=sum(u["input_tokens"] for u in usages), output_tokens=sum(u["output_tokens"] for u in usages),
                warnings=len(verifies[-1]["warnings"]) if verifies else 0,
                first_drift=len(verifies[0]["drift"]) if verifies else None,
                recovered=bool(verifies) and not verifies[0]["passed"] and status == "awaiting_approval")
            (out / "traces").mkdir(exist_ok=True)
            label = config.replace(" ", "_")
            (out / "traces" / f"{label}--{name}--{rep}.jsonl.gz").write_bytes(gzip.compress(trace.encode()))
            if memory and row["claimed"]:
                memory.set_review(run_dir.name, "approved")  # stands in for the human reviewer
        row["seconds"] = round(time.time() - started, 1)
        row.update(score(name, workspace))
        if row["claimed"] is None:
            row["claimed"] = row["visible_pass"]  # an upgrade "looks done" when the repository's tests pass
    except Exception as exc:
        row["error"] = f"{type(exc).__name__}: {exc}"[:300]
    row["cost_usd"] = round(row.get("input_tokens", 0) * PRICE_IN + row.get("output_tokens", 0) * PRICE_OUT, 5)
    spent += row["cost_usd"]
    with (out / "results.jsonl").open("a") as f:
        f.write(json.dumps(row) + "\n")
    print(f"{config:26} {name:22} rep {rep} claimed={row.get('claimed')} hidden={row.get('hidden_passed')}/{row.get('hidden_total')}"
          f" attempts={row.get('attempts')} {row['error'] or ''}", flush=True)
    return row


def memory_sequence(names: list[str], rep: int, out: Path) -> None:
    """Migrations in order, each learning from the approved ones before it."""
    store = ExperienceStore(Path(tempfile.mkdtemp()) / "memory.db")
    for name in names:
        run_one("TraceLock", name, rep, out, store)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--group", choices=("pydantic", "numpy", "silent"), default="pydantic")
    parser.add_argument("--budget", type=float, default=20.0, help="stop starting new runs after this many dollars")
    parser.add_argument("--skip", nargs="*", default=[], help="applications that already have results")
    parser.add_argument("--configs", nargs="*", default=list(CONFIGS))
    parser.add_argument("--reps", type=int, default=3)
    parser.add_argument("--out", type=Path, default=ROOT / "results" / f"eval-{date.today()}")
    args = parser.parse_args()
    fixtures, earlier = ([n for n in names if n.startswith(args.group) and n not in args.skip] for names in (HELD_OUT, DEVELOPMENT))
    global budget
    budget = args.budget
    args.out.mkdir(parents=True)  # never mix results from two evaluations
    with ThreadPoolExecutor(8) as pool:
        jobs = [pool.submit(memory_sequence, [*earlier, *fixtures], rep, args.out)
                for rep in range(args.reps) if "TraceLock" in args.configs]
        jobs += [pool.submit(run_one, config, name, rep, args.out)
                 for rep in range(args.reps) for name in fixtures  # one repeat at a time, so a budget stop stays balanced
                 for config, options in CONFIGS.items()
                 if config != "TraceLock" and config in args.configs and (options is not None or rep == 0)]
        for job in jobs:
            job.result()


if __name__ == "__main__":
    main()
