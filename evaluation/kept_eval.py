"""Do the tests that TraceLock adds to a patch catch wrong patches of other agents? No model is called: recorded plans are repeated.

For each application, a TraceLock run that still passes the verifier provides the tests. They are then run on every patch
that the ordinary test-driven agent produced for the same application, and compared with the hidden tests.

Usage: uv run python -m evaluation.kept_eval
"""
import gzip
import json
import tempfile
from pathlib import Path

from app.agent import graph
from app.execution.patch import is_test, read_files
from evaluation import harness
from runner import sandbox_runner as sandbox

RESULTS = harness.ROOT / "results"
ROUNDS = ("eval-silent", "eval-silent-2", "eval-silent-6")
TEACHERS = (*ROUNDS, "memory-trials")  # two applications are verified only in later runs


def repeat(name: str, trace: Path, **options) -> tuple[str, Path]:
    """(status, run directory) after making the recorded plans again."""
    events = [json.loads(line) for line in gzip.open(trace, "rt")]
    plans = iter([graph.Proposal(**{k: e[k] for k in graph.Proposal.model_fields if k in e}) for e in events if e["event"] == "plan"])

    def recorded(*_):
        if (plan := next(plans, None)) is None:
            raise graph.llm.ModelUnavailable("no recorded plan left")
        return plan, {"input_tokens": 0, "output_tokens": 0}

    graph.llm.generate, graph.llm.use_tools = recorded, lambda *_: []
    root, spec, corpus = harness.load(name)
    work = Path(tempfile.mkdtemp())
    (work / "run").mkdir()
    return graph.Migration(root / "repo", spec, corpus, work / "run", None, **options).run(work / "checkpoints.db"), work / "run"


def new_tests(name: str) -> dict[str, str]:
    """The tests that the first verified TraceLock patch brings."""
    for trace in sorted(t for r in TEACHERS for t in (RESULTS / r / "traces").glob(f"TraceLock*--{name}--*.gz")):
        status, run = repeat(name, trace)
        if status == "awaiting_approval":
            patch = json.loads((run / "patch.json").read_text())
            return {p: patch["files"][p] for p in patch["added_tests"]}
    return {}


def main() -> None:
    rows = []
    for name in (n for n in harness.HELD_OUT if n.startswith("silent")):
        tests = new_tests(name)
        if not tests:
            print(name, "no verified run to repeat", flush=True)
            continue
        spec = harness.load(name)[1]
        for trace in sorted(t for r in ROUNDS for t in (RESULTS / r / "traces").glob(f"B2*--{name}--*.gz")):
            _, run = repeat(name, trace, fingerprint=False)
            code = {p: text for p, text in read_files(run / "workspace").items() if not is_test(p)}
            result = sandbox.run_tests(harness.environment(spec, "to_version"), {**code, **tests})
            judged = harness.score(name, run / "workspace")
            rows.append({"application": name, "trace": trace.name, "tests": sum(t.count("\ndef test_") for t in tests.values()), "passed": result["passed"],
                         "own_tests_pass": judged["visible_pass"], "hidden_tests_pass": judged["hidden_pass"], "caught": not result["ok"]})
            print(rows[-1], flush=True)
    (RESULTS / "kept-tests.json").write_text(json.dumps(rows, indent=1) + "\n")
    wrong, right = ([r for r in rows if r["hidden_tests_pass"] is ok] for ok in (False, True))
    print(f"wrong patches caught: {sum(r['caught'] for r in wrong)} of {len(wrong)}; right patches flagged: {sum(r['caught'] for r in right)} of {len(right)}")


if __name__ == "__main__":
    main()
