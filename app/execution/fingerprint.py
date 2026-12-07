"""Compare observed behavior before and after an upgrade. No LLM judgment involved."""
import math

FLOAT_TOLERANCE = 1e-9


def _diff(before, after, path: str) -> list[dict]:
    if type(before) is not type(after):
        return [{"kind": "type_mismatch", "path": path, "before": before, "after": after}]
    if isinstance(before, dict):
        if before.keys() != after.keys():
            return [{"kind": "structural_mismatch", "path": path, "before": before, "after": after}]
        return [d for k in before for d in _diff(before[k], after[k], f"{path}.{k}")]
    if isinstance(before, list):
        if len(before) != len(after):
            return [{"kind": "structural_mismatch", "path": path, "before": before, "after": after}]
        return [d for i, (b, a) in enumerate(zip(before, after)) for d in _diff(b, a, f"{path}[{i}]")]
    if isinstance(before, float):
        same = math.isclose(before, after, rel_tol=FLOAT_TOLERANCE) or (math.isnan(before) and math.isnan(after))
        return [] if same else [{"kind": "numerical_drift", "path": path, "before": before, "after": after}]
    return [] if before == after else [{"kind": "value_mismatch", "path": path, "before": before, "after": after}]


def compare(baseline: dict, candidate: dict) -> list[dict]:
    """All differences in results and exception types. Details of an exception are reported by error_changes."""
    drift = []
    for case_id, before in baseline.items():
        after = candidate.get(case_id)
        if after is None:
            found = [{"kind": "missing_output", "path": "", "before": before, "after": None}]
        elif before["exception"] != after["exception"]:
            found = [{"kind": "exception_change", "path": "", "before": before, "after": after}]
        else:
            found = _diff(before["output"], after["output"], "output")
        drift += [{"case": case_id, **d} for d in found]
    return drift


def split_drift(drift: list[dict], baseline: dict, recorded: set[str]) -> tuple[list[dict], list[dict]]:
    """Separate differences that block a migration from ones that only warn the reviewer.

    Blocking: an input that used to work now behaves differently, or a recorded input that used to be rejected is now
    accepted. How an invalid input fails may change: maintainers accept that in real migrations.
    """
    blocking, warning = [], []
    for d in drift:
        rejected_before = baseline[d["case"]]["exception"] is not None
        now_accepted = d["after"] is not None and rejected_before and d["after"].get("exception") is None
        blocks = not rejected_before or (now_accepted and d["case"] in recorded)
        (blocking if blocks else warning).append(d)
    return blocking, warning


def _as_error(observation: dict) -> list[dict]:
    return [{"loc": [], "type": observation["exception"] or "accepted", "msg": observation.get("detail", "")[:200]}]


def error_changes(baseline: dict, candidate: dict, failures: list[dict]) -> list[dict]:
    """What changed for inputs that fail, one entry per kind of change with an example.

    Covers a different exception (`failures`) and the same exception with other codes, locations or messages.
    """
    changes = {}
    pairs = [(d["case"], _as_error(d["before"]), _as_error(d["after"] or {"exception": "no result"})) for d in failures]
    for case_id, before in baseline.items():
        after = candidate.get(case_id)
        if after and before["exception"] and before["exception"] == after["exception"]:
            pairs.append((case_id, before.get("errors") or [], after.get("errors") or []))
    for case_id, old, new in pairs:
        if old != new:
            key = (tuple(e["type"] for e in old), tuple(e["type"] for e in new))
            changes.setdefault(key, {"case": case_id, "before": old, "after": new, "count": 0})["count"] += 1
    return list(changes.values())
