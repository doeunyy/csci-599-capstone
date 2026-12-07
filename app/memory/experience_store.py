"""Migration Experience Store: worked examples that survive sessions, restarts and redeploys.

A worked example is a migration that a person approved: which behavior changes the upgrade caused, which mistakes the
agent made on the way, and the code change that passed verification. It is advice: every reuse is verified again.
"""
import ast
import difflib
import json
import re
import time
from pathlib import Path

from app.db import connect

MAX_TEXT = 300
MAX_CODE = 8_000  # characters of one code change
MAX_EXAMPLES = 2
CONTEXT = 5  # unchanged lines around a change
VERSION = ("dependency", "from_version", "to_version")

SCHEMA = """
CREATE TABLE IF NOT EXISTS examples (
    run_id TEXT PRIMARY KEY,
    dependency TEXT NOT NULL,
    from_version TEXT NOT NULL,
    to_version TEXT NOT NULL,
    fixes TEXT NOT NULL,
    mistakes TEXT NOT NULL,
    code TEXT NOT NULL,
    correction TEXT NOT NULL,
    code_patterns TEXT NOT NULL,
    review TEXT NOT NULL DEFAULT 'pending',
    uses INTEGER NOT NULL DEFAULT 0,
    misses INTEGER NOT NULL DEFAULT 0,
    created_at REAL NOT NULL
)"""

DECISIONS = """
CREATE TABLE IF NOT EXISTS decisions (
    change_id TEXT NOT NULL,
    dependency TEXT NOT NULL,
    from_version TEXT NOT NULL,
    to_version TEXT NOT NULL,
    change TEXT NOT NULL,
    choice TEXT NOT NULL,
    project TEXT NOT NULL,
    created_at REAL NOT NULL,
    PRIMARY KEY (change_id, dependency, from_version, to_version)
)"""


def _type_name(value) -> str:
    if isinstance(value, dict) and "dtype" in value:
        return value["dtype"]
    return "None" if value is None else type(value).__name__


def signature(drift: dict) -> str:
    """Name a kind of failure independently of the application it occurred in."""
    before, after = drift["before"], drift["after"]
    if drift["kind"] == "exception_change":
        codes = sorted(set(re.findall(r"\[type=(\w+)", after.get("detail", ""))))
        return f"exception:{before['exception']}->{after['exception']}:{''.join(codes[:1])}"
    if drift["kind"] == "type_mismatch":
        return f"type_mismatch:{_type_name(before)}->{_type_name(after)}"
    if drift.get("path", "").endswith(".dtype"):
        return f"type_mismatch:{before}->{after}"
    if drift["kind"] == "value_mismatch" and isinstance(before, str):
        try:
            if json.loads(before) == json.loads(after):
                return "json_text_format"
        except ValueError:
            pass
        return "text_changed"
    return drift["kind"]


def code_patterns(files: dict[str, str]) -> set[str]:
    """Method names called and type names annotated in the repository."""
    found = set()
    for content in files.values():
        for node in ast.walk(ast.parse(content)):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
                found.add(f"call:{node.func.attr}")
            if isinstance(node, ast.AnnAssign):
                found |= {f"type:{n.id}" for n in ast.walk(node.annotation) if isinstance(n, ast.Name)}
    return found


def _plain(source: str) -> list[str]:
    """Code without comments and docstrings: text in them could carry instructions from one project to another."""
    tree = ast.parse(source)
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)) and ast.get_docstring(node) is not None:
            node.body = node.body[1:] or [ast.Pass()]
    return ast.unparse(tree).splitlines()


def code_change(before: dict[str, str], after: dict[str, str]) -> str:
    """What a migration changed, as a diff."""
    parts = []
    for path, new in after.items():
        if (old := before.get(path, "")) != new:
            parts += list(difflib.unified_diff(_plain(old), _plain(new), n=CONTEXT, lineterm=""))[2:]
    return "\n".join(parts)


class ExperienceStore:
    def __init__(self, path: Path):
        self.path = path
        with connect(path) as db:
            db.execute(SCHEMA)
            db.execute(DECISIONS)

    def add(self, run_id: str, spec: dict, fixes: dict[str, str], mistakes: list[str], code: str, correction: str, patterns: set[str]) -> bool:
        """Remember a verified migration. A run that continued after review replaces its earlier example."""
        with connect(self.path) as db:
            db.execute("DELETE FROM examples WHERE run_id=?", (run_id,))
            if not code or len(code) + len(correction) > MAX_CODE:  # nothing learned, or too specific to one large repository
                return False
            db.execute("INSERT INTO examples (run_id, dependency, from_version, to_version, fixes, mistakes, code, correction, code_patterns, created_at)"
                       " VALUES (?,?,?,?,?,?,?,?,?,?)",
                       (run_id, spec["dependency"], spec["from_version"], spec["to_version"],
                        json.dumps({k: v[:MAX_TEXT] for k, v in fixes.items()}), json.dumps(mistakes), code, correction, json.dumps(sorted(patterns)), time.time()))
        return True

    def recall(self, spec: dict, patterns: set[str], failures: set[str]) -> list[dict]:
        """Examples that together solved as many of the present failures as possible. Similar code decides between equals.

        Only migrations a human approved are recalled, so injected text cannot spread between sessions.
        """
        found = [e for e in self.all() if e["review"] == "approved" and all(e[k] == spec[k] for k in VERSION)]
        for e in found:
            known = set(e.pop("code_patterns"))
            e["score"] = len(known & patterns) / (len(known | patterns) or 1) * (e["uses"] - e["misses"] + 1) / (e["uses"] + 1)
        chosen, open_failures = [], set(failures)
        while found and len(chosen) < MAX_EXAMPLES:
            best = max(found, key=lambda e: (len(open_failures & e["fixes"].keys()), e["score"]))
            found.remove(best)
            chosen.append(best)
            open_failures -= best["fixes"].keys()
        return chosen

    def record_reuse(self, recalled: dict[str, list[str]], still_failing: set[str]) -> None:
        """An example missed when a failure it had solved was still there after the agent saw it."""
        with connect(self.path) as db:
            for run_id, solved in recalled.items():
                db.execute("UPDATE examples SET uses=uses+1, misses=misses+? WHERE run_id=?", (int(bool(still_failing & set(solved))), run_id))

    def set_review(self, run_id: str, review: str) -> None:
        with connect(self.path) as db:
            db.execute("UPDATE examples SET review=? WHERE run_id=?", (review, run_id))

    def decide(self, spec: dict, project: str, changes: list[dict], choice: str) -> None:
        """Remember what the reviewer chose. The latest choice for a kind of change and field counts."""
        with connect(self.path) as db:
            db.executemany("INSERT OR REPLACE INTO decisions VALUES (?,?,?,?,?,?,?,?)", [
                (c["id"], spec["dependency"], spec["from_version"], spec["to_version"],
                 c["text"] + (f" (field {c['field']})" if c["field"] else ""), choice, project, time.time()) for c in changes])

    def decisions(self) -> list[dict]:
        with connect(self.path) as db:
            return [dict(r) for r in db.execute("SELECT * FROM decisions ORDER BY created_at DESC")]

    def earlier_decisions(self, spec: dict) -> dict[str, dict]:
        """Choices for the same upgrade. They are suggestions: only the reviewer can accept a change."""
        return {d["change_id"]: d for d in self.decisions() if all(d[k] == spec[k] for k in VERSION)}

    def accepted_before(self, spec: dict) -> set[str]:
        return {i for i, d in self.earlier_decisions(spec).items() if d["choice"] == "accept"}

    def all(self) -> list[dict]:
        with connect(self.path) as db:
            rows = [dict(r) for r in db.execute("SELECT * FROM examples ORDER BY created_at DESC")]
        return [{**r, **{k: json.loads(r[k]) for k in ("fixes", "mistakes", "code_patterns")}} for r in rows]
