"""Migration Experience Store: lessons that survive sessions, restarts and redeploys.

A lesson links a failure signature (computed by code from observed drift) to the
strategy that removed it. Lessons are advisory: every reuse is re-verified.
"""
import ast
import json
import re
import time
from pathlib import Path

from app.db import connect

MAX_TEXT = 300

SCHEMA = """
CREATE TABLE IF NOT EXISTS experiences (
    id INTEGER PRIMARY KEY,
    run_id TEXT NOT NULL,
    dependency TEXT NOT NULL,
    from_version TEXT NOT NULL,
    to_version TEXT NOT NULL,
    failure_signature TEXT NOT NULL,
    failed_strategy TEXT NOT NULL,
    successful_strategy TEXT NOT NULL,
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


class ExperienceStore:
    def __init__(self, path: Path):
        self.path = path
        with connect(path) as db:
            db.execute(SCHEMA)
            db.execute(DECISIONS)

    def add(self, run_id: str, spec: dict, failed: str, fixes: dict[str, str], patterns: set[str]) -> None:
        with connect(self.path) as db:
            db.execute("DELETE FROM experiences WHERE run_id=?", (run_id,))  # a run that continued after review
            db.executemany(
                "INSERT INTO experiences (run_id, dependency, from_version, to_version, failure_signature,"
                " failed_strategy, successful_strategy, code_patterns, created_at) VALUES (?,?,?,?,?,?,?,?,?)",
                [(run_id, spec["dependency"], spec["from_version"], spec["to_version"], sig,
                  failed[:MAX_TEXT], fix[:MAX_TEXT], json.dumps(sorted(patterns)), time.time())
                 for sig, fix in fixes.items()],
            )

    def recall(self, spec: dict, patterns: set[str], limit: int = 8) -> list[dict]:
        """Best lesson per failure signature for this upgrade, most applicable code first.

        Only lessons from patches a human approved are recalled, so injected text cannot spread between sessions.
        """
        with connect(self.path) as db:
            rows = [dict(r) for r in db.execute(
                "SELECT * FROM experiences WHERE dependency=? AND from_version=? AND to_version=? AND review='approved'",
                (spec["dependency"], spec["from_version"], spec["to_version"]))]
        for row in rows:
            known = set(json.loads(row["code_patterns"]))
            overlap = len(known & patterns) / (len(known | patterns) or 1)
            row["confidence"] = (row["uses"] - row["misses"] + 1) / (row["uses"] + 1)
            row["score"] = overlap * row["confidence"]
        best = {}
        for row in sorted(rows, key=lambda r: r["score"], reverse=True):
            best.setdefault(row["failure_signature"], row)
        return list(best.values())[:limit]

    def record_reuse(self, recalled: dict[str, str], seen_signatures: set[str]) -> None:
        """A recalled lesson misses when its failure still occurred after it was offered."""
        with connect(self.path) as db:
            for row_id, sig in recalled.items():
                db.execute("UPDATE experiences SET uses=uses+1, misses=misses+? WHERE id=?",
                           (int(sig in seen_signatures), int(row_id)))

    def set_review(self, run_id: str, review: str) -> None:
        with connect(self.path) as db:
            db.execute("UPDATE experiences SET review=? WHERE run_id=?", (review, run_id))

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
        version = ("dependency", "from_version", "to_version")
        return {d["change_id"]: d for d in self.decisions() if all(d[k] == spec[k] for k in version)}

    def accepted_before(self, spec: dict) -> set[str]:
        return {i for i, d in self.earlier_decisions(spec).items() if d["choice"] == "accept"}

    def all(self) -> list[dict]:
        with connect(self.path) as db:
            return [dict(r) for r in db.execute("SELECT * FROM experiences ORDER BY id DESC")]
