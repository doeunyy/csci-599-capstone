"""Inputs that break one declared rule of a record: a pattern, a bound, a length, a forbidden extra field, a validator.

Recorded calls are mostly valid, so the fingerprint rarely sees how invalid input is refused. Each input here takes a
recorded record and changes one field so that it breaks one rule of its class. Whether the old version really refuses
it is decided by running it, not here. Source is parsed, never executed.
"""
import ast

from app.execution.optional_inputs import _add
from app.execution.patch import is_test
from app.execution.variants import _edit, final_inputs, key, walk, with_inputs

MAX_CALLS = 120
BOUNDS = {"ge": -1, "gt": 0, "le": 1, "lt": 0}  # how far past the bound the value goes
EXTRA = "unexpected_field"


def _keywords(call: ast.expr) -> dict:
    """Constant keyword arguments of Field(...), constr(...), conint(...) and the like."""
    if not isinstance(call, ast.Call):
        return {}
    found = {}
    for k in call.keywords:
        try:
            found[k.arg] = ast.literal_eval(k.value)  # also -500.0, which is not a single constant
        except (ValueError, TypeError, SyntaxError, MemoryError, RecursionError):
            continue
    return {name: value for name, value in found.items() if name and isinstance(value, (str, int, float, bool))}


def _rules(value, options: dict) -> list[tuple[str, object]]:
    """(rule, input that breaks it) for one field, starting from its recorded value."""
    found = []
    if options.get("regex") or options.get("pattern"):
        if isinstance(value, str):
            found.append(("pattern", f"{value}!"))
    for name, step in BOUNDS.items():
        bound = options.get(name)
        if isinstance(bound, (int, float)) and not isinstance(bound, bool) and isinstance(value, (int, float)):
            found.append((f"{name} {bound}", bound + step))
    if isinstance(options.get("min_length"), int) and options["min_length"] > 0 and isinstance(value, str):
        found.append((f"min_length {options['min_length']}", value[:options["min_length"] - 1]))
    if isinstance(options.get("max_length"), int) and isinstance(value, str):
        found.append((f"max_length {options['max_length']}", "x" * (options["max_length"] + 1)))
    for name in ("min_items", "min_length"):
        if isinstance(options.get(name), int) and options[name] > 0 and isinstance(value, list):
            found.append((f"{name} {options[name]}", value[:options[name] - 1]))
    for name in ("max_items", "max_length"):
        if isinstance(options.get(name), int) and isinstance(value, list) and value:
            found.append((f"{name} {options[name]}", value[:1] * (options[name] + 1)))
    return found


def _forbids_extra(node: ast.ClassDef) -> bool:
    """`class Config: extra = Extra.forbid` (Pydantic 1) or `model_config = ConfigDict(extra="forbid")` (Pydantic 2)."""
    for item in ast.walk(node):
        if isinstance(item, ast.Assign) and any(isinstance(t, ast.Name) and t.id == "extra" for t in item.targets):
            value = item.value
            if (isinstance(value, ast.Attribute) and value.attr == "forbid") or (isinstance(value, ast.Constant) and value.value == "forbid"):
                return True
        if isinstance(item, ast.keyword) and item.arg == "extra" and isinstance(item.value, ast.Constant) and item.value.value == "forbid":
            return True
    return False


def _validated(node: ast.ClassDef) -> set[str]:
    """Fields that a field validator of the class checks."""
    names = set()
    for item in node.body:
        if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)):
            for deco in item.decorator_list:
                if isinstance(deco, ast.Call) and getattr(deco.func, "id", getattr(deco.func, "attr", "")) in ("validator", "field_validator"):
                    names |= {a.value for a in deco.args if isinstance(a, ast.Constant) and isinstance(a.value, str)}
    return names


def _read(files: dict[str, str]) -> list[dict]:
    """Per record class: its fields under the names it accepts, the options of each, whether extra fields are refused."""
    classes = []
    for path, text in files.items():
        if not path.endswith(".py") or is_test(path):
            continue
        for node in ast.walk(ast.parse(text)):
            if not isinstance(node, ast.ClassDef):
                continue
            fields, checked = {}, _validated(node)
            for item in node.body:
                if isinstance(item, ast.AnnAssign) and isinstance(item.target, ast.Name) and not item.target.id.startswith("_"):
                    options = {**_keywords(item.annotation), **_keywords(item.value)}
                    name = options.get("alias") or item.target.id
                    fields[name] = {**options, "validated": item.target.id in checked or "*" in checked}
            if fields:
                classes.append({"fields": fields, "forbid": _forbids_extra(node)})
    return classes


def _breaks(record: dict, cls: dict) -> list[tuple[str, tuple, object]]:
    """(what it breaks, path inside the record, new value); an empty path adds an extra field."""
    found = []
    for name, value in record.items():
        options = cls["fields"].get(name, {})
        found += [(f"{name} breaks {rule}", (name,), new) for rule, new in _rules(value, options)]
        if options.get("validated"):
            if isinstance(value, str):
                found.append((f"{name} blank for its validator", (name,), " "))
            elif isinstance(value, list) and value and all(isinstance(v, str) for v in value):
                found.append((f"{name} with a blank item for its validator", (name,), [*value, " "]))
    if cls["forbid"]:
        found.append((f"extra field {EXTRA}", (), 1))
    return found


def violate(files: dict[str, str], corpus: list[dict]) -> list[dict]:
    """Recorded calls with one record changed to break one of its rules, taking turns between records."""
    classes = _read(files)
    streams, done = [], set()
    for case in corpus:
        inputs = final_inputs(case)
        for path, node in walk(inputs):
            if not (isinstance(node, dict) and node and len(path) >= 2 and all(isinstance(k, str) for k in node)):
                continue
            for cls in classes:
                if set(node) <= set(cls["fields"]):  # a record of this class: every key is one of its fields
                    for what, inner, value in _breaks(node, cls):
                        if (case["call"], what) not in done:  # one recorded call per rule is enough
                            done.add((case["call"], what))
                            streams.append((case, path, what, inner, value))
    found, seen = [], set()
    for case, path, what, inner, value in streams:
        inputs = final_inputs(case)
        new_inputs = _edit(inputs, (*path, *inner), value) if inner else _add(inputs, path, EXTRA, value)
        new = with_inputs(case, new_inputs)
        if key(new) not in seen and len(found) < MAX_CALLS:
            seen.add(key(new))
            found.append({"id": f"{case['id']}: {what}", **new})
    return found
