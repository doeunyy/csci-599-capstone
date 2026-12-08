"""How many changed refusals the fingerprint sees with and without inputs that break declared rules. No model is called.

Usage: uv run python -m evaluation.errors_probe
Rules: evaluation/ERRORS.md. The final patches of round 2 are rebuilt from their traces and compared with the original
application, once on the inputs the verifier used before (`expand`, `fill`, `synthesize`) and once with `violate` added.
"""
import gzip
import json
from pathlib import Path

from app.execution.coverage import synthesize
from app.execution.fingerprint import compare, error_changes, split_drift
from app.execution.optional_inputs import fill
from app.execution.patch import read_files
from app.execution.sandbox_client import environment
from app.execution.variants import expand
from app.execution.violations import violate
from evaluation.decisions_eval import rebuild
from evaluation.harness import load
from runner import sandbox_runner as sandbox

ROOT = Path(__file__).parent
APPS = ["pydantic_09_invoices", "pydantic_10_weather", "pydantic_11_recipes", "pydantic_12_fleet", "pydantic_13_leave", "pydantic_14_scores"]


def _seen(old: dict, new: dict, ids: list[str]) -> dict:
    """Inputs the old version refuses, those whose refusal changed, and kinds of change as the reviewer sees them."""
    sub = {i: old[i] for i in ids if i in old}
    refused = [i for i in sub if sub[i]["exception"] == "ValidationError"]
    changed = [i for i in refused if i in new and (new[i]["exception"], new[i].get("errors")) != (sub[i]["exception"], sub[i].get("errors"))]
    _, failures = split_drift(compare(sub, new), sub, set())
    kinds = {(tuple(e["type"] for e in c["before"]), tuple(e["type"] for e in c["after"])) for c in error_changes(sub, new, failures)}
    return {"inputs": len(sub), "refused_by_old": len(refused), "refusal_changed": len(changed), "kinds": sorted(map(str, kinds))}


def main() -> None:
    out = []
    for name in APPS:
        root, spec, corpus = load(name)
        original = read_files(root / "repo")
        before = expand(corpus) + fill(original, corpus) + synthesize(original, corpus)
        added = violate(original, corpus)
        old = sandbox.profile(environment(spec, "from_version"), original, before + added)
        for path in sorted((ROOT / "results" / "eval-final" / "traces").glob(f"TraceLock*--{name}--*")):
            plans = [e for e in map(json.loads, gzip.open(path, "rt")) if e["event"] == "plan"]
            new = sandbox.profile(environment(spec, "to_version"), read_files(rebuild(name, plans, 99)), before + added)
            a, b = _seen(old, new, [c["id"] for c in before]), _seen(old, new, [c["id"] for c in before + added])
            out.append({"run": path.name, "before": a, "with_violations": b, "new_kinds": sorted(set(b["kinds"]) - set(a["kinds"]))})
            print(name, path.name, len(a["kinds"]), "->", len(b["kinds"]), "kinds", flush=True)
    target = ROOT / "results" / "eval-errors-probe"
    target.mkdir(exist_ok=True)
    (target / "probe.json").write_text(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
