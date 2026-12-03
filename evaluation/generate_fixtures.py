"""Have a model that knows nothing about TraceLock write the held-out applications and their hidden tests.

The only judge of a hidden test is the original application on the original dependency version. The first version
that passes the ground-truth check is kept, before any agent has run on it.

Usage: uv run python -m evaluation.generate_fixtures
"""
import json
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from google.genai import types
from pydantic import BaseModel

from app import llm
from runner import sandbox_runner as sandbox

FIXTURES = Path(__file__).parent / "fixtures"
UPGRADES = {"pydantic": ("1.10.27", "2.14.4", "Pydantic"), "numpy": ("1.26.4", "2.4.0", "NumPy")}
DOMAINS = {
    "pydantic_09_invoices": "invoicing for freelancers",
    "pydantic_10_weather": "readings from weather stations",
    "pydantic_11_recipes": "a recipe and meal-planning service",
    "pydantic_12_fleet": "delivery vehicle tracking",
    "pydantic_13_leave": "employee leave requests",
    "pydantic_14_scores": "an online game leaderboard",
    "numpy_02_meters": "billing from electricity meter readings",
    "numpy_03_audio": "levels and mixing of short audio clips",
    "numpy_04_grades": "exam grading and class statistics",
    "numpy_05_sensors": "temperature sensors in greenhouses",
    "numpy_06_stock": "warehouse stock counts and reorder points",
    "numpy_07_routes": "distances and loads of delivery routes",
}
PROMPT = """Write a small, realistic Python application for this domain: {domain}.
It is production code from 2021 that uses {library} {old} and only the standard library besides that.
No network, files, clock or randomness. Plain functions take JSON-like arguments and return JSON-like values.

Return:
- package: a short lowercase package name
- models_py and service_py: the two modules of the package (import as `from <package>.models import ...`). Together use at
  least four different {library} 1 features or behaviors that changed in {library} 2. Let them appear naturally.
- visible_tests: a pytest file with three short tests such a team would really have written
- recorded_calls: 4 to 6 typical production calls: an id, a service function name, and its positional arguments as a JSON array
- hidden_tests: a pytest file with 6 to 8 tests of exact observable behavior under {library} {old} that callers rely on.
  Use other inputs than the recorded calls and cover each changed behavior. Compare with literal expected values.
"""


def env(dependency: str, version: str) -> dict:
    return {"dependency": dependency, "version": version}


class Call(BaseModel):
    id: str
    function: str
    args_json: str


class App(BaseModel):
    package: str
    models_py: str
    service_py: str
    visible_tests: str
    recorded_calls: list[Call]
    hidden_tests: str


def problems(app: App, dependency: str) -> tuple[list[str], dict, list]:
    pkg = app.package
    old, new, library = UPGRADES[dependency]
    files = {"requirements.txt": f"{dependency}=={old}\n", f"{pkg}/__init__.py": "", f"{pkg}/models.py": app.models_py,
             f"{pkg}/service.py": app.service_py, "tests/test_service.py": app.visible_tests}
    hidden = {"test_hidden.py": app.hidden_tests}
    found = []
    try:
        corpus = [{"id": c.id, "call": f"{pkg}.service:{c.function}", "args": json.loads(c.args_json)} for c in app.recorded_calls]
    except ValueError as exc:
        return [f"args_json is not JSON: {exc}"], files, []
    if any(not isinstance(c["args"], list) for c in corpus):
        return ["args_json must be a JSON array of positional arguments"], files, []
    for label, extra in (("visible", None), ("hidden", hidden)):
        result = sandbox.run_tests(env(dependency, old), files, extra)
        if not result["ok"] or not result["passed"]:
            found.append(f"{label} tests must pass on {library} {old}:\n{result['output'][-2500:]}")
    observed = sandbox.profile(env(dependency, old), files, corpus)
    if len(observed) != len(corpus) or sum(o["exception"] is None for o in observed.values()) < len(corpus) - 1:
        found.append(f"recorded calls must succeed on {library} {old}: {json.dumps(observed)[:1500]}")
    if not found and sandbox.run_tests(env(dependency, new), files, hidden)["ok"]:
        found.append(f"the hidden tests still pass after a bare upgrade to {library} 2, so nothing changed")
    return found, files, corpus


def generate(name: str, domain: str) -> str:
    if (FIXTURES / name).exists():
        return f"{name}: exists"
    dependency = name.split("_")[0]
    old, new, library = UPGRADES[dependency]
    prompt = PROMPT.format(domain=domain, library=library, old=old.rsplit(".", 1)[0])
    request, issues = prompt, []
    for attempt in range(1, 6):
        resp, _ = llm._request(request, types.GenerateContentConfig(
            response_mime_type="application/json", response_schema=App, thinking_config=types.ThinkingConfig(thinking_level="high")))
        app = resp.parsed
        issues, files, corpus = problems(app, dependency)
        if not issues:
            root = FIXTURES / name
            for rel, text in {**{f"repo/{k}": v for k, v in files.items()}, "hidden_tests/test_hidden.py": app.hidden_tests}.items():
                target = root / rel
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text(text)
            (root / "fixture.json").write_text(json.dumps({"name": name, "dependency": dependency, "from_version": old,
                                                           "to_version": new, "editable": [f"{app.package}/"]}, indent=2) + "\n")
            (root / "corpus.json").write_text(json.dumps(corpus, indent=1) + "\n")
            return f"{name}: accepted on attempt {attempt}"
        request = (prompt + "\nYour previous version:\n" + app.model_dump_json()
                   + "\nIt was rejected. Fix it, keeping what works. Problems:\n" + "\n".join(issues))
    return f"{name}: gave up ({issues[0][:200]})"


if __name__ == "__main__":
    with ThreadPoolExecutor(6) as pool:
        results = list(pool.map(lambda item: generate(*item), DOMAINS.items()))
    print("\n".join(results))
    sys.exit(any("gave up" in r for r in results))
