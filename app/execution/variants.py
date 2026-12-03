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
        return [str(value), value + 0.5, -(value + 0.5)]
    if isinstance(value, float):
        return [str(value), int(value)]
    if isinstance(value, str):
        return [7, "7", None, *([value + "Z"] if _is_datetime(value) else [])]
    return []


def _walk(node, path=()):
    yield path, node
    items = node.items() if isinstance(node, dict) else enumerate(node) if isinstance(node, list) else ()
    for key, child in items:
        yield from _walk(child, (*path, key))


def _edit(args: list, path: tuple, value=None, drop: bool = False) -> list:
    args = copy.deepcopy(args)
    parent = args
    for key in path[:-1]:
        parent = parent[key]
    if drop:
        del parent[path[-1]]
    else:
        parent[path[-1]] = value
    return args


def _rename_key(args: list, path: tuple) -> list:
    """The same arguments with one dictionary key replaced by the number 7."""
    args = copy.deepcopy(args)
    parent = args
    for key in path[:-2]:
        parent = parent[key]
    mapping = parent[path[-2]]
    parent[path[-2]] = {"__pairs__": [[7 if k == path[-1] else k, v] for k, v in mapping.items()]}
    return args


def expand(corpus: list[dict]) -> list[dict]:
    """The recorded cases followed by their variants, without duplicates."""
    seen = {json.dumps([c["call"], c["args"]], sort_keys=True) for c in corpus}
    variants = []
    for case in corpus:
        for path, node in _walk(case["args"]):
            if not path:
                continue
            where = ".".join(map(str, path[1:])) or "arg"
            changed = [(f"{where}={v!r}", _edit(case["args"], path, v)) for v in _alternatives(node)]
            if isinstance(path[-1], str):
                changed.append((f"{where} omitted", _edit(case["args"], path, drop=True)))
                if len(path) > 2:
                    changed.append((f"{where} renamed to 7", _rename_key(case["args"], path)))
            for label, args in changed:
                key = json.dumps([case["call"], args], sort_keys=True)
                if key not in seen:
                    seen.add(key)
                    variants.append({"id": f"{case['id']}: {label}", "call": case["call"], "args": args})
    return corpus + variants[:MAX_VARIANTS]
