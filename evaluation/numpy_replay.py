"""Replay the final patches of round 4 and name the hidden tests that still fail. No model is called.

Usage: uv run python -m evaluation.numpy_replay
Rule (evaluation/NUMPY.md, amendment of 2026-12-06): a hidden test counts as impossible only if its own body uses a
name NumPy 2 removed and the replayed patch passes every other hidden test.
"""
import gzip
import json
import re
from pathlib import Path

from app.execution.patch import read_files
from app.execution.sandbox_client import environment
from evaluation.decisions_eval import rebuild
from evaluation.harness import load
from runner import sandbox_runner as sandbox

RESULTS = Path(__file__).parent / "results" / "eval-numpy"


def main() -> None:
    rows = {(r["config"].replace(" ", "_"), r["fixture"], r["rep"]): r
            for r in map(json.loads, (RESULTS / "results.jsonl").read_text().splitlines())}
    out = []
    for path in sorted((RESULTS / "traces").glob("*")):
        config, name, rep = path.name.removesuffix(".jsonl.gz").split("--")
        if name == "numpy_01_photos":  # not graded (NUMPY.md)
            continue
        plans = [e for e in map(json.loads, gzip.open(path, "rt")) if e["event"] == "plan"]
        root, spec, _ = load(name)
        result = sandbox.run_tests(environment(spec, "to_version"), read_files(rebuild(name, plans, 99)), read_files(root / "hidden_tests"))
        row = rows[(config, name, int(rep))]
        out.append({"run": path.name, "recorded": row["hidden_passed"], "replayed": result["passed"], "total": row["hidden_total"],
                    "failed": re.findall(r"^FAILED \S+::(\w+)", result["output"], re.M)})
        print(out[-1], flush=True)
    (RESULTS / "replay-2026-12-06.json").write_text(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
