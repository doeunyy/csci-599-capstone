"""Widen the fingerprint: derive nearby inputs from the recorded ones, deterministically.

Rules are generic type-boundary changes. They know nothing about any application or dependency.
"""
import copy
import json
from datetime import datetime

MAX_VARIANTS = 250


def _is_datetime(text: str) -> bool:
    try:
        return "T" in text and datetime.fromisoformat(text).tzinfo is None
    except ValueError:
        return False


def _alternatives(value) -> list:
    if value is None or isinstance(value, bool):
        return []
    if isinstance(value, int):
        return [value + 100, str(value), value + 0.5, -(value + 0.5), value * 1000]  # an ordinary value first: reviewers see it as the example
    if isinstance(value, float):
        return [value + 0.1, str(value), int(value)] if abs(value) < 1e15 else [str(value)]  # 0.1 has no exact binary form, so lost precision shows
    if isinstance(value, str):
        return [7, "7", None, *([value + "Z"] if _is_datetime(value) else [])]
    return []


def walk(node, path=()):
    yield path, node
    items = node.items() if isinstance(node, dict) else enumerate(node) if isinstance(node, list) else ()
    for name, child in items:
        yield from walk(child, (*path, name))


def _edit(inputs: list, path: tuple, value=None, drop: bool = False) -> list:
    inputs = copy.deepcopy(inputs)
    parent = inputs
    for part in path[:-1]:
        parent = parent[part]
    if drop:
        del parent[path[-1]]
    else:
        parent[path[-1]] = value
    return inputs


def _rename_key(inputs: list, path: tuple) -> list:
    """The same inputs with one dictionary key replaced by the number 7."""
    parent = inputs
    for part in path[:-1]:
        parent = parent[part]
    return _edit(inputs, path[:-1], {"__pairs__": [[7 if k == path[-1] else k, v] for k, v in parent.items()]})


def final_inputs(case: dict) -> list:
    """Positional and keyword arguments of the call that is observed: the last one, when methods were called."""
    return case["then"][-1][1:] if case.get("then") else [case["args"], case.get("kwargs", {})]


def with_inputs(case: dict, inputs: list) -> dict:
    if not case.get("then"):
        return {"call": case["call"], "args": inputs[0], "kwargs": inputs[1]}
    return {**{k: case[k] for k in ("call", "args", "kwargs")}, "then": [*case["then"][:-1], [case["then"][-1][0], *inputs]]}


def _variants(case: dict):
    inputs = final_inputs(case)
    for path, node in walk(inputs):
        if len(path) < 2 or path[-1] == "dtype":
            continue
        where = ".".join(map(str, path[1:]))
        for value in _alternatives(node):
            yield f"{where}={value!r}", _edit(inputs, path, value)
        if isinstance(path[-1], str) and path[-1] != "__array__":
            yield f"{where} omitted", _edit(inputs, path, drop=True)
            if len(path) > 2:
                yield f"{where} renamed to 7", _rename_key(inputs, path)


def key(case: dict) -> str:
    return json.dumps([case["call"], case["args"], case.get("kwargs", {}), case.get("then", [])], sort_keys=True)


def expand(corpus: list[dict]) -> list[dict]:
    """The recorded cases followed by their variants, without duplicates, taking turns between cases."""
    seen = {key(c) for c in corpus}
    found = []
    streams = [(case, _variants(case)) for case in corpus]
    while streams and len(found) < MAX_VARIANTS:
        for case, stream in list(streams):
            label, inputs = next(stream, (None, None))
            if label is None:
                streams.remove((case, stream))
                continue
            new = with_inputs(case, inputs)
            if key(new) not in seen:
                seen.add(key(new))
                found.append({"id": f"{case['id']}: {label}", **new})
    return corpus + found[:MAX_VARIANTS]
