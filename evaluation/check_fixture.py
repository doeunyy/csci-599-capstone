"""Ground-truth check: the fixture must behave as claimed before any agent runs on it.

Usage: uv run python -m evaluation.check_fixture pydantic_01_orders
"""
import json
import sys
from pathlib import Path

from app.execution.patch import read_files
from app.execution.sandbox_client import environment
from runner import sandbox_runner as sandbox

FIXTURES = Path(__file__).parent / "fixtures"


def main(name: str) -> int:
    root = FIXTURES / name
    spec = json.loads((root / "fixture.json").read_text())
    ok = True
    # (version, visible tests should pass, hidden tests should pass). After a bare upgrade visible tests may do either.
    for version, visible_ok, hidden_ok in [(spec["from_version"], True, True), (spec["to_version"], None, False)]:
        for label, expected, hidden in [("visible", visible_ok, None), ("hidden", hidden_ok, read_files(root / "hidden_tests"))]:
            result = sandbox.run_tests({**environment(spec, "from_version"), "version": version}, read_files(root / "repo"), hidden)
            passed = result["ok"] and result["passed"] > 0
            ok &= expected is None or passed == expected
            lines = result["output"].strip().splitlines()
            print(f"{version:8} {label:8} {'pass' if passed else 'FAIL'} (expected {'either' if expected is None else 'pass' if expected else 'FAIL'}) | {lines[-1] if lines else ''}")
    print("fixture valid" if ok else "FIXTURE INVALID")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
