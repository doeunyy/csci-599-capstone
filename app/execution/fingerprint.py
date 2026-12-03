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
    """Differences that block a migration. Details of an exception are reported by error_detail_changes instead."""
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


def error_detail_changes(baseline: dict, candidate: dict) -> list[dict]:
    """Same exception type, but different codes, locations or messages for callers that read them.

    Often impossible to reproduce on a new major version, so these warn the reviewer instead of blocking.
    One entry per kind of change, with an example input.
    """
    changes = {}
    for case_id, before in baseline.items():
        after = candidate.get(case_id)
        if not after or not before["exception"] or before["exception"] != after["exception"]:
            continue
        old, new = before.get("errors") or [], after.get("errors") or []
        if old != new:
            key = (tuple(e["type"] for e in old), tuple(e["type"] for e in new))
            changes.setdefault(key, {"case": case_id, "before": old, "after": new, "count": 0})["count"] += 1
    return list(changes.values())
