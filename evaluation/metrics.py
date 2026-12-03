"""Aggregate raw evaluation results. Errors count as failures.

Usage: uv run python -m evaluation.metrics evaluation/results/eval-YYYY-MM-DD
"""
import json
import statistics as st
import sys
from pathlib import Path

from evaluation.harness import CONFIGS, DEVELOPMENT


def rate(values) -> float | None:
    values = list(values)
    return round(sum(map(bool, values)) / len(values), 3) if values else None


def percentile(values: list[float], q: float) -> float:
    ordered = sorted(values)
    return ordered[min(len(ordered) - 1, round(q * (len(ordered) - 1)))]


def summarize(rows: list[dict]) -> dict:
    ok = [r for r in rows if not r["error"]]
    claimed = [r for r in ok if r["claimed"]]
    by_rep = [rate(r.get("hidden_pass") for r in rows if r["rep"] == rep) for rep in sorted({r["rep"] for r in rows})]
    retried = [r for r in ok if r.get("first_drift")]
    return {
        "runs": len(rows), "errors": len(rows) - len(ok),
        "migration_success_rate": rate(r.get("hidden_pass") for r in rows),
        "success_rate_by_repeat": by_rep,
        "success_rate_stdev": round(st.stdev(by_rep), 3) if len(by_rep) > 1 else None,
        "hidden_test_pass_rate": round(sum(r.get("hidden_passed", 0) for r in rows) / (sum(r.get("hidden_total", 0) for r in rows) or 1), 3),
        "reported_success_rate": rate(r.get("claimed") for r in rows),
        "false_success_rate": rate(not r["hidden_pass"] for r in claimed),
        "recovery_rate": rate(r["recovered"] for r in retried),
        "mean_attempts": round(st.mean(r["attempts"] for r in ok), 2) if ok else None,
        "mean_first_attempt_drift": round(st.mean(r["first_drift"] for r in retried), 1) if retried else None,
        "mean_input_tokens": round(st.mean(r["input_tokens"] for r in ok)) if ok else None,
        "mean_output_tokens": round(st.mean(r["output_tokens"] for r in ok)) if ok else None,
        "mean_cost_usd": round(st.mean(r["cost_usd"] for r in ok), 4) if ok else None,
        "latency_p50_s": percentile([r["seconds"] for r in ok], 0.5) if ok else None,
        "latency_p95_s": percentile([r["seconds"] for r in ok], 0.95) if ok else None,
    }


def detector(rows: list[dict]) -> dict:
    """Does the fingerprint notice migrations that break hidden tests? Judged on patches made without it."""
    judged = [r for r in rows if not r["error"] and not r["config"].startswith("TraceLock")]
    broken, fine = [r for r in judged if not r["hidden_pass"]], [r for r in judged if r["hidden_pass"]]
    return {"patches": len(judged), "broken": len(broken), "recall": rate(r["drift_found"] for r in broken),
            "false_positive_rate": rate(r["drift_found"] for r in fine), "correct_patches": len(fine)}


def main(out: Path) -> None:
    rows = [json.loads(line) for line in (out / "results.jsonl").read_text().splitlines()]
    held = [r for r in rows if r["fixture"] not in DEVELOPMENT]
    dev = [r for r in rows if r["fixture"] in DEVELOPMENT]
    fixtures = sorted({r["fixture"] for r in held})
    summary = {
        "agent_versions": sorted({r["agent"] for r in rows}),
        "total_cost_usd": round(sum(r["cost_usd"] for r in rows), 2),
        "held_out": {c: summarize([r for r in held if r["config"] == c]) for c in CONFIGS},
        "development": {"TraceLock": summarize(dev)},
        "held_out_success_by_fixture": {
            c: {f: rate(r.get("hidden_pass") for r in held if r["config"] == c and r["fixture"] == f) for f in fixtures} for c in CONFIGS},
        "fingerprint_detector_held_out": detector(held),
    }
    (out / "summary.json").write_text(json.dumps(summary, indent=1) + "\n")
    print(json.dumps(summary, indent=1))


if __name__ == "__main__":
    main(Path(sys.argv[1]))
