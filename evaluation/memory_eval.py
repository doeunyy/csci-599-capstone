"""Does experience from earlier projects help with a new one? Rules: evaluation/MEMORY.md

Usage: uv run python -m evaluation.memory_eval seed                      # no model: repeats recorded plans
       uv run python -m evaluation.memory_eval run NAME [NAME ...] [--budget USD]
"""
import argparse
import gzip
import json
import shutil
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from app.agent import graph
from app.memory.experience_store import ExperienceStore
from evaluation import harness

TEACHERS = ("silent_pydantic_1_tickets", "silent_pydantic_2_parcels", "silent_pydantic_3_clinic",
            "silent_pydantic_4_rentals", "silent_pydantic_7_catering")
OUT = harness.ROOT / "results" / "eval-memory"
SEED = OUT / "memory.db"


def repeat(name: str, trace: Path, memory: ExperienceStore) -> str:
    """Feed the plans of an earlier run through the present verifier. They become an example only if they still pass it."""
    events = [json.loads(line) for line in gzip.open(trace, "rt")]
    plans = iter([graph.Proposal(**{k: e[k] for k in graph.Proposal.model_fields}) for e in events if e["event"] == "plan"])

    def recorded(*_):
        if (plan := next(plans, None)) is None:
            raise graph.llm.ModelUnavailable("no recorded plan left")
        return plan, {"input_tokens": 0, "output_tokens": 0}

    graph.llm.generate, graph.llm.use_tools = recorded, lambda *_: []
    root, spec, corpus = harness.load(name)
    work = Path(tempfile.mkdtemp())
    run_dir = work / f"{name}--{trace.name.split('--')[-1].split('.')[0]}"
    run_dir.mkdir()
    status = graph.Migration(root / "repo", spec, corpus, run_dir, memory).run(work / "checkpoints.db")
    if status == "awaiting_approval":
        memory.set_review(run_dir.name, "approved")  # stands in for the human reviewer
    return status


def seed() -> None:
    OUT.mkdir(parents=True)
    memory = ExperienceStore(SEED)
    for name in TEACHERS:
        for trace in sorted((harness.ROOT / "results").glob(f"eval-silent*/traces/TraceLock*--{name}--*.gz")):
            status = repeat(name, trace, memory)
            print(name, trace.name, status, flush=True)
            if status == "awaiting_approval":
                break


def run(names: list[str], budget: float) -> None:
    harness.budget = budget

    def one(config: str, name: str, rep: int) -> None:
        memory = None
        if config == "TraceLock":  # every run starts from the same experience and cannot pass anything on
            copy = Path(tempfile.mkdtemp()) / "memory.db"
            shutil.copy(SEED, copy)
            memory = ExperienceStore(copy)
        harness.run_one(config, name, rep, OUT, memory)

    with ThreadPoolExecutor(6) as pool:
        jobs = [pool.submit(one, config, name, rep) for rep in range(3) for name in names for config in ("TraceLock", "TraceLock without memory")]
        for job in jobs:
            job.result()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("step", choices=("seed", "run"))
    parser.add_argument("names", nargs="*")
    parser.add_argument("--budget", type=float, default=0.45)
    args = parser.parse_args()
    seed() if args.step == "seed" else run(args.names, args.budget)
