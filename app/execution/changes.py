"""Group behavior differences into changes a reviewer can decide on."""
import hashlib
import json
import re

STRUCTURE = {"output", "fields", "repr", "value", "values", "dtype", "shape"}  # parts of a path that the recorder adds
TEXT = {
    "text_changed": "Text changes", "json_text_format": "JSON text is formatted differently", "numerical_drift": "A number changes",
    "value_mismatch": "A value changes", "structural_mismatch": "Fields or items appear or disappear", "missing_output": "No result any more",
    "error_details": "Error codes, locations or messages change",
}


def digest(difference: dict) -> str:
    """Identifies one exact difference, so that accepting it never accepts another one."""
    return hashlib.sha256(json.dumps([difference[k] for k in ("case", "path", "kind", "before", "after")]).encode()).hexdigest()


def field(difference: dict) -> str:
    """The field a difference is about, or an empty string."""
    errors = (difference["after"] or {}).get("errors") if difference["kind"] == "exception_change" else None
    names = [p for e in (errors or [])[:1] for p in e["loc"]] if errors else re.findall(r"[A-Za-z_]\w*", difference["path"])
    return next((n for n in reversed(names) if not n.isdigit() and n not in STRUCTURE), "")


def describe(signature: str) -> str:
    kind, _, rest = signature.partition(":")
    if kind == "type_mismatch":
        return "Type changes: " + rest.replace("->", " to ")
    if kind == "exception":
        change, _, code = rest.partition(":")
        before, after = change.split("->")
        if before == "None":
            return f"Worked before, now fails: {after}" + (f" ({code})" if code else "")
        return f"Failed before ({before}), now accepted" if after == "None" else f"Fails with {after} instead of {before}"
    return TEXT.get(kind, signature)


def group(drift: list[dict]) -> list[dict]:
    """One entry per kind of difference and field, the most frequent first."""
    groups = {}
    for d in drift:
        key = (d["signature"], field(d))
        entry = groups.setdefault(key, {
            "id": hashlib.sha256("|".join(key).encode()).hexdigest()[:12], "signature": key[0], "field": key[1], "text": describe(key[0]),
            "example": {k: d[k] for k in ("case", "before", "after")}, "differences": []})
        entry["differences"].append(digest(d))
    return sorted(groups.values(), key=lambda g: -len(g["differences"]))
