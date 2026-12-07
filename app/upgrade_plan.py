"""Plan the upgrade of every dependency of a project as a few steps, each verified and approved on its own.

Upgrades that change nothing together form the first step and need no model. Each of the others is a step for the agent.
"""
import json
import time
from pathlib import Path

from app.db import connect
from app.execution.patch import read_files
from app.scanner import BREAKS, SAFE, SILENT, TESTS_ONLY, Original, Scanner

SCHEMA = """
CREATE TABLE IF NOT EXISTS plans (
    project TEXT PRIMARY KEY, steps TEXT NOT NULL, left_out TEXT NOT NULL, pull_request TEXT NOT NULL DEFAULT '', created_at REAL NOT NULL
)"""
FINISHED = ("applied", "rejected", "failed", "error", "undone")


def largest(units: list[dict], base: dict, fits) -> dict:
    """`base` plus as many units as work together. Halves a group that does not, so that few checks are needed."""
    if not units:
        return base
    whole = {k: v for unit in (base, *units) for k, v in unit.items()}
    if fits(whole):
        return whole
    if len(units) == 1:
        return base
    middle = len(units) // 2
    return largest(units[middle:], largest(units[:middle], base, fits), fits)


def works(original: Original, packages: dict[str, str]) -> bool:
    """Do all tests still pass, with the same behavior, when these packages are upgraded at once?"""
    (name, version), *others = packages.items()
    try:
        return original.check(name, version, dict(others))[0] not in (BREAKS, SILENT)
    except RuntimeError:  # these versions cannot be installed together
        return False


def make_plan(upgrades: list[dict], fits) -> tuple[list[dict], dict[str, str]]:
    """(steps, why each remaining package is left out)"""
    quiet = [u for u in upgrades if u["outcome"] in (SAFE, TESTS_ONLY)]
    risky = [u for u in upgrades if u["outcome"] in (BREAKS, SILENT)]
    together = largest([{u["dependency"]: u["to_version"]} for u in quiet], {}, fits)
    for u in risky:  # some only work once the others are upgraded too
        together = largest([{u["dependency"]: u["to_version"], **u["together"]}], together, fits)
    steps = [{"packages": together, "agent": False, "why": "Together, tests pass and no difference was found"}] if together else []
    # Known vulnerabilities first, then the upgrades that change least.
    later = sorted((u for u in risky if u["dependency"] not in together),
                   key=lambda u: (not u["advisories"], sum(len(c["differences"]) for c in u["changes"]), u["dependency"]))
    steps += [{"packages": {u["dependency"]: u["to_version"]}, "agent": True, "why": u["outcome"].capitalize()} for u in later]
    planned = {name for step in steps for name in step["packages"]}
    left_out = {u["dependency"]: "conflicts with the other upgrades" if u in quiet else u["outcome"] for u in upgrades if u["dependency"] not in planned}
    return [{**step, "run_id": ""} for step in steps], left_out


class Plans:
    def __init__(self, db_path: Path, projects: Path, scanner: Scanner):
        self.db_path, self.projects, self.scanner = db_path, projects, scanner
        with connect(db_path) as db:
            db.execute(SCHEMA)

    def get(self, project: str) -> dict | None:
        with connect(self.db_path) as db:
            row = db.execute("SELECT * FROM plans WHERE project=?", (project,)).fetchone()
        return {**dict(row), "steps": json.loads(row["steps"]), "left_out": json.loads(row["left_out"])} if row else None

    def _save(self, plan: dict) -> None:
        with connect(self.db_path) as db:
            db.execute("INSERT OR REPLACE INTO plans VALUES (?,?,?,?,?)", (
                plan["project"], json.dumps(plan["steps"]), json.dumps(plan["left_out"]), plan["pull_request"], plan["created_at"]))

    def make(self, project: str) -> None:
        """Try the scanned upgrades together. Runs in its own thread."""
        started = time.time()
        with self.scanner.running:
            try:
                self.scanner.set_status(project, "planning: recording current behavior")
                root = self.projects / project
                original = Original(json.loads((root / "fixture.json").read_text()), read_files(root / "repo"), json.loads((root / "corpus.json").read_text()))

                def fits(packages: dict[str, str]) -> bool:
                    self.scanner.set_status(project, f"planning: trying {len(packages)} upgrade{'s' if len(packages) > 1 else ''} together")
                    return works(original, packages)

                steps, left_out = make_plan(self.scanner.results(project), fits)
                self._save({"project": project, "steps": steps, "left_out": left_out, "pull_request": "", "created_at": time.time()})
                self.scanner.set_status(project, "")
                self.scanner.activity.note("Upgrade plan", project, f"{len(steps)} steps", seconds=time.time() - started)
            except Exception as exc:
                reason = f"failed: {type(exc).__name__}: {exc}"[:300]
                self.scanner.set_status(project, reason)
                self.scanner.activity.note("Upgrade plan", project, reason, failed=True, seconds=time.time() - started)

    def next_step(self, project: str, status: dict[str, str]) -> dict | None:
        """The step to start now. `status` holds the state of every run. None while a step is open, or when all are done."""
        for step in (self.get(project) or {"steps": []})["steps"]:
            if not step["run_id"]:
                return step
            if status.get(step["run_id"]) not in FINISHED:
                return None
        return None

    def started(self, project: str, step: dict, run_id: str) -> None:
        plan = self.get(project)
        for s in plan["steps"]:
            if s["packages"] == step["packages"]:
                s["run_id"] = run_id
        self._save(plan)

    def published(self, project: str, url: str) -> None:
        self._save({**self.get(project), "pull_request": url})
