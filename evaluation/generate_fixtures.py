"""Have a model that knows nothing about TraceLock write the held-out applications and their hidden tests.

The only judge of a hidden test is the original application on the original dependency version. The first version
that passes the ground-truth check is kept, before any agent has run on it.

Usage: uv run python -m evaluation.generate_fixtures NAME_PREFIX
"""
import ast
import json
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from google.genai import types
from pydantic import BaseModel

from app import llm
from evaluation.harness import PRICE_IN, PRICE_OUT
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
    "silent_numpy_1_print": "ink use of a print shop",
    "silent_numpy_2_water": "water levels of reservoirs",
    "silent_numpy_3_votes": "counting votes in local elections",
    "silent_pydantic_1_tickets": "event ticket sales",
    "silent_pydantic_2_parcels": "parcel labels and tracking",
    "silent_pydantic_3_clinic": "appointments of a small clinic",
    "silent_numpy_4_loans": "repayment plans of a credit union",
    "silent_numpy_5_solar": "yield of rooftop solar panels",
    "silent_numpy_6_marathon": "split times of a marathon",
    "silent_numpy_7_dosage": "dosage tables of a veterinary practice",
    "silent_pydantic_4_rentals": "bicycle rentals",
    "silent_pydantic_5_donations": "donations to a charity",
    "silent_pydantic_6_courses": "course enrollment of an adult school",
    "silent_pydantic_7_catering": "orders of a catering company",
    "silent_pydantic_8_kennel": "stays at a dog kennel",
    "silent_pydantic_9_archive": "loans of a museum archive",
    "silent_pydantic_10_repairs": "repair jobs of a phone workshop",
    "silent_pydantic_11_garden": "plots of a community garden",
    "silent_pydantic_12_choir": "rehearsals and members of a choir",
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

BUDGET_USD = 0.45
SILENT = """
Choose only changes that are silent: after the upgrade to {library} 2 the code still runs without errors and every visible test still
passes, but some returned values differ. Hidden tests compare returned values only. They do not import {library} and do not test exceptions.
"""
spent = 0.0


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


def problems(app: App, dependency: str, silent: bool) -> tuple[list[str], dict, list]:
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
    if silent and not found:
        tree = ast.parse(app.hidden_tests)
        modules = {a.name for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names} | {
            n.module or "" for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)}
        if any(m.split(".")[0] == dependency for m in modules) or "raises" in app.hidden_tests:
            found.append(f"hidden tests must not import {library} or test exceptions")
        visible = sandbox.run_tests(env(dependency, new), files)
        if not visible["ok"]:
            found.append(f"visible tests must still pass after the upgrade to {library} {new}:\n{visible['output'][-1500:]}")
        total, still = (sandbox.run_tests(env(dependency, v), files, hidden)["passed"] for v in (old, new))
        if total - still < 3:
            found.append(f"only {total - still} hidden tests fail after the upgrade, at least 3 must")
    if not found and sandbox.run_tests(env(dependency, new), files, hidden)["ok"]:
        found.append(f"the hidden tests still pass after a bare upgrade to {library} 2, so nothing changed")
    return found, files, corpus


def generate(name: str, domain: str) -> str:
    if (FIXTURES / name).exists():
        return f"{name}: exists"
    global spent
    silent = name.startswith("silent")
    dependency = next(d for d in UPGRADES if d in name)
    old, new, library = UPGRADES[dependency]
    prompt = PROMPT.format(domain=domain, library=library, old=old.rsplit(".", 1)[0]) + (SILENT.format(library=library) if silent else "")
    request, issues = prompt, []
    for attempt in range(1, 9 if silent else 6):
        if silent and spent >= BUDGET_USD:
            return f"{name}: gave up (budget reached)"
        config = types.GenerateContentConfig(response_mime_type="application/json", response_schema=App,
                                             thinking_config=types.ThinkingConfig(thinking_level="low" if silent else "high"))
        try:
            resp, usage = llm._request(request, config)
        except llm.ModelUnavailable:
            continue
        spent += usage["input_tokens"] * PRICE_IN + usage["output_tokens"] * PRICE_OUT
        app = resp.parsed
        if app is None:  # no valid structure, ask again
            continue
        issues, files, corpus = problems(app, dependency, silent)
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
        print(f"{name} attempt {attempt}: {issues[0][:70]!r}", flush=True)  # never the hidden tests themselves
        request = (prompt + "\nYour previous version:\n" + app.model_dump_json()
                   + "\nIt was rejected. Fix it, keeping what works. Problems:\n" + "\n".join(issues))
    return f"{name}: gave up ({issues[0][:200]})"


if __name__ == "__main__":
    with ThreadPoolExecutor(6) as pool:
        results = list(pool.map(lambda item: generate(*item), (d for d in DOMAINS.items() if d[0].startswith(sys.argv[1]))))
    print("\n".join(results), f"\ncost ${spent:.2f}")
    sys.exit(any("gave up" in r for r in results))
