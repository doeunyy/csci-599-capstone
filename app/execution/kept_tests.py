"""Turn behavior that an upgrade would have changed unnoticed into ordinary tests for the repository.

Written by code, never by the model. A test is kept only if it passed before the upgrade, fails when only the version
is raised, and passes with the patch.
"""
import re
from keyword import iskeyword

from app.execution import sandbox_client as sandbox
from app.execution.patch import is_test

MAX_TESTS = 10
MAX_PER_CHANGE = 2  # tests for one kind of change in one function
MAX_CASE = 2_000  # characters of one test's inputs and result

HEADER = '''"""Behavior that the tests did not check before {dependency} was upgraded to {version}.

Each expected value was recorded with {dependency} {old}. Each test fails when the upgrade is made without adapting the code.
"""
{imports}

def exact(value):
    """Keeps 1, 1.0 and "1" apart. An object counts as its fields."""
    if isinstance(value, dict):
        return {{exact(k): exact(v) for k, v in value.items()}}
    if isinstance(value, (list, tuple)):
        return [exact(v) for v in value]
    if isinstance(value, (set, frozenset)):
        return {{exact(v) for v in value}}
    if hasattr(value, "isoformat"):
        return type(value).__name__, value.isoformat()
    if isinstance(value, (bool, int, float, str, type(None))):
        return next(t.__name__ for t in (bool, int, float, str, type(None)) if isinstance(value, t)), value
    if hasattr(value, "dtype"):
        return str(value.dtype), value.tolist()
    return exact(vars(value))
'''


class NotLiteral(Exception):
    pass


def name(text) -> str:
    """Recordings are untrusted. A name that is not one could smuggle code into the test file."""
    if not isinstance(text, str) or not all(part.isidentifier() and not iskeyword(part) for part in text.split(".")):
        raise NotLiteral
    return text


def literal(value) -> str:
    """Python source for a recorded argument or result."""
    if isinstance(value, list):
        return f"[{', '.join(map(literal, value))}]"
    if not isinstance(value, dict):
        return repr(value)
    if value.keys() == {"__array__", "dtype"}:
        return f"numpy.array({value['__array__']!r}, dtype={value['dtype']!r})[()]"
    if value.keys() == {"dtype", "value"}:
        return f"numpy.array({literal(value['value'])}, dtype={value['dtype']!r})[()]"
    if value.keys() == {"dtype", "shape", "values"}:
        return f"numpy.array({literal(value['values'])}, dtype={value['dtype']!r}).reshape({literal(value['shape'])})"
    if value.keys() == {"__pairs__"}:
        return "{" + ", ".join(f"{literal(k)}: {literal(v)}" for k, v in value["__pairs__"]) + "}"
    if value.keys() == {"__set__"}:
        return f"{{{', '.join(map(literal, value['__set__']))}}}" if value["__set__"] else "set()"
    if value.keys() == {"__type__", "value"} and value["__type__"] in ("date", "time", "datetime"):
        return f"datetime.{value['__type__']}.fromisoformat({literal(value['value'])})"
    if "__class__" in value and "fields" in value:
        return literal(value["fields"])
    if any(str(k).startswith("__") for k in value):  # other objects
        raise NotLiteral
    return "{" + ", ".join(f"{k!r}: {literal(v)}" for k, v in value.items()) + "}"


def _arguments(args: list, kwargs: dict) -> str:
    return ", ".join([*map(literal, args), *(f"{name(k)}={literal(v)}" for k, v in kwargs.items())])


def _test(number: int, case: dict, expected) -> str:
    module, function = map(name, case["call"].split(":"))
    lines = [f"result = {module}.{function}({_arguments(case['args'], case.get('kwargs', {}))})"]
    steps = case.get("then", [])
    for i, (method, args, kwargs) in enumerate(steps):
        lines.append(f"{'result = ' if i == len(steps) - 1 else ''}result.{name(method)}({_arguments(args, kwargs)})")
    label = re.sub(r"\W+", "_", ".".join([function, *(s[0] for s in steps[-1:])])).strip("_").lower()
    body = "\n".join(f"    {line}" for line in [*lines, f"assert exact(result) == exact({literal(expected)})"])
    return f"def test_{label}_{number}():\n{body}\n"


def choose(broken: dict[str, list[str]], corpus: list[dict], baseline: dict) -> dict[str, str]:
    """Test name -> source. Takes turns between kinds of change and functions, real calls before derived ones."""
    cases, groups = {c["id"]: c for c in corpus}, {}
    for kind, ids in broken.items():
        for case_id in ids:
            if case_id in cases and case_id in baseline and baseline[case_id]["exception"] is None:
                groups.setdefault((kind, cases[case_id]["call"]), []).append(case_id)
    tests, used = {}, set()
    for _ in range(MAX_PER_CHANGE):
        for ids in groups.values():
            while ids and len(tests) < MAX_TESTS:
                if (case_id := ids.pop(0)) in used:
                    continue
                used.add(case_id)
                try:
                    source = _test(len(tests) + 1, cases[case_id], baseline[case_id]["output"])
                except NotLiteral:
                    continue
                if len(source) <= MAX_CASE:
                    tests[source[4:source.index("(")]] = source
                    break
    return tests


def _module(spec: dict, tests: dict[str, str], modules: set[str]) -> str:
    text = "\n\n".join(tests.values())
    modules = {*modules, *(m for m, use in {"numpy": "numpy.array(", "datetime": ".fromisoformat("}.items() if use in text)}
    head = HEADER.format(dependency=spec["dependency"], version=spec["to_version"], old=spec["from_version"],
                         imports="".join(f"import {m}\n" for m in sorted(modules)))
    return f"{head}\n\n{text}"


def write(spec: dict, original: dict[str, str], upgraded: dict[str, str], patched: dict[str, str],
          broken: dict[str, list[str]], corpus: list[dict], baseline: dict) -> dict[str, str]:
    """Path -> content of the new test file, or nothing when no candidate proves itself."""
    tests, modules = choose(broken, corpus, baseline), {c["call"].split(":")[0] for c in corpus}
    folder = "tests/" if any(p.startswith("tests/") for p in original) else ""
    path = f"{folder}test_kept_{re.sub(r'[^a-z0-9]+', '_', (spec['dependency'] + '_' + spec['to_version']).lower())}.py"
    if not tests or path in original:
        return {}

    def used(tests: dict[str, str]) -> set[str]:
        return {m for m in modules if any(f"result = {m}." in source for source in tests.values())}

    def failed(version: str, files: dict[str, str]) -> set[str]:
        code = {p: text for p, text in files.items() if not is_test(p)}
        result = sandbox.run_tests(sandbox.environment(spec, version), {**code, path: _module(spec, tests, used(tests))})
        names = set(re.findall(r"^FAILED \S+::(\w+)", result["output"], re.M))
        return names if result["passed"] + len(names) == len(tests) else set(tests)  # anything unclear counts as failed

    wrong = failed("from_version", original) | failed("to_version", patched)
    tests = {test: source for test, source in tests.items() if test not in wrong}
    if tests:
        needed = failed("to_version", upgraded)
        tests = {test: source for test, source in tests.items() if test in needed}
    return {path: _module(spec, tests, used(tests))} if tests else {}
