"""Find out which dependency upgrades are safe for a project, without a model.

Every newer release is installed in a sandbox. Then the project's tests run and its recorded behavior is compared.
"""
import json
import re
import threading
import time
from collections import Counter
from pathlib import Path

import httpx

from app.activity import Activity
from app.advisories import advice, advisories, secure_version
from app.db import connect
from app.execution import behavior
from app.execution import sandbox_client as sandbox
from app.execution.changes import group
from app.execution.patch import read_files
from app.importer import runtime_names
from app.packages import between, releases

SCHEMA = """
CREATE TABLE IF NOT EXISTS upgrades (
    project TEXT NOT NULL, dependency TEXT NOT NULL, module TEXT NOT NULL, from_version TEXT NOT NULL, to_version TEXT NOT NULL,
    outcome TEXT NOT NULL, tests_before INTEGER NOT NULL, tests_after INTEGER NOT NULL, changes TEXT NOT NULL,
    last_same TEXT NOT NULL DEFAULT '', first_different TEXT NOT NULL DEFAULT '', checked_at REAL NOT NULL,
    together TEXT NOT NULL DEFAULT '{}', PRIMARY KEY (project, dependency)
);
CREATE TABLE IF NOT EXISTS watches (
    project TEXT PRIMARY KEY, every_s REAL NOT NULL, checked_at REAL NOT NULL DEFAULT 0, status TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS advisories (
    project TEXT NOT NULL, dependency TEXT NOT NULL, version TEXT NOT NULL, found TEXT NOT NULL, PRIMARY KEY (project, dependency)
)"""
DAY_S = 24 * 3600
SAFE, BREAKS, SILENT, UNKNOWN = "safe", "breaks tests", "changes behavior silently", "could not be checked"
TESTS_ONLY = "tests pass, not used by any compared call"


def classify(tests_before: int, tests_after: int, blocking: list[dict], uses: int) -> str:
    if tests_after < tests_before:
        return BREAKS
    return SILENT if blocking else SAFE if uses else TESTS_ONLY


def first_different(versions: list[str], differs) -> tuple[str, str]:
    """(last release that behaves the same, first one that does not). The last release in the list is known to differ."""
    low, high = 0, len(versions) - 1
    while low < high:
        middle = (low + high) // 2
        low, high = (low, middle) if differs(versions[middle]) else (middle + 1, high)
    return versions[low - 1] if low else "", versions[low]


def running(status: str) -> bool:
    """A failed check leaves its reason as the status. It must not stop the next one."""
    return bool(status) and not status.startswith("failed")


class Original:
    """What a project does today: its tests and its recorded behavior. Upgrades are compared with it."""

    def __init__(self, spec: dict, files: dict[str, str], calls: list[dict]):
        self.spec, self.files = spec, files
        self.current = current = dict(spec.get("environment", {}))
        if spec.get("dependency"):
            current |= {"dependency": spec["dependency"], "version": spec["from_version"]}
        self.python = current.get("python", "3.12")
        self.packages = sandbox.installed(current)
        self.recorded = calls + (sandbox.record(current, files) if spec.get("source") or not calls else [])
        self.corpus = behavior.widen(files, self.recorded)
        self.baseline, self.corpus = behavior.stable_baseline(current, files, self.corpus, self.recorded) if self.corpus else ({}, [])
        reached = sandbox.reach(current, files, [c for c in self.corpus if c["id"] in self.baseline]) if self.baseline else {}
        self.used = Counter(module for modules in reached.values() for module in modules)
        self.passing = sandbox.run_tests(current, files)["passed"]
        if not self.passing and not self.baseline:
            raise RuntimeError("no test passes and no behavior could be recorded")

    def uses(self, name: str) -> int:
        """How many compared calls run code of a package."""
        return max((self.used[m] for m in self.packages.get(name, {}).get("modules", [])), default=0)

    def check(self, name: str, version: str, others: dict[str, str] | None = None) -> tuple[str, int, list[dict]]:
        """(outcome, passing tests, behavior differences) after upgrading one package, or several together."""
        env = sandbox.environment_with(self.spec, name, version, others)
        after = sandbox.run_tests(env, self.files)["passed"]
        blocking, _ = behavior.differences(self.baseline, behavior.observe(env, self.files, self.corpus, self.baseline), self.recorded) if self.corpus else ([], [])
        return classify(self.passing, after, blocking, self.uses(name)), after, blocking


class Scanner:
    def __init__(self, db_path: Path, projects: Path):
        self.db_path, self.projects, self.running, self.activity = db_path, projects, threading.Lock(), Activity(db_path)
        self.after_scheduled = lambda project: None  # the service prepares upgrades here
        with connect(db_path) as db:
            for statement in SCHEMA.split(";"):
                db.execute(statement)
            if "together" not in {r["name"] for r in db.execute("PRAGMA table_info(upgrades)")}:  # created by an earlier version
                db.execute("ALTER TABLE upgrades ADD COLUMN together TEXT NOT NULL DEFAULT '{}'")
            db.execute("UPDATE watches SET status=''")  # a scan interrupted by a restart runs again when due

    def results(self, project: str) -> list[dict]:
        with connect(self.db_path) as db:
            rows = [dict(r) for r in db.execute("SELECT * FROM upgrades WHERE project=?", (project,))]
            known = {(r["dependency"], r["version"]): json.loads(r["found"]) for r in db.execute("SELECT * FROM advisories WHERE project=?", (project,))}
        order = [SILENT, BREAKS, UNKNOWN, TESTS_ONLY, SAFE]
        found = [{**r, "changes": json.loads(r["changes"]), "together": json.loads(r["together"]),
                  "advisories": known.get((r["dependency"], r["from_version"]), [])} for r in rows]
        return sorted(({**u, "advice": advice(u), "secure_version": secure_version(u["advisories"])} for u in found),
                      key=lambda u: (not u["advisories"], order.index(u["outcome"]), u["dependency"]))

    def vulnerable(self, project: str) -> dict[str, list[dict]]:
        """Known vulnerabilities per direct dependency, also of those that have no newer release."""
        with connect(self.db_path) as db:
            return {r["dependency"]: json.loads(r["found"]) for r in db.execute("SELECT * FROM advisories WHERE project=? AND found!='[]'", (project,))}

    def _look_up(self, project: str, name: str, version: str) -> None:
        """Vulnerabilities become known at any time, so every scan asks again."""
        try:
            found = advisories(name, version)
        except (httpx.HTTPError, ValueError):
            return  # keep what is known; the next scan asks again
        with connect(self.db_path) as db:
            db.execute("INSERT OR REPLACE INTO advisories VALUES (?,?,?,?)", (project, name, version, json.dumps(found)))

    def watch(self, project: str) -> dict:
        with connect(self.db_path) as db:
            row = db.execute("SELECT * FROM watches WHERE project=?", (project,)).fetchone()
        return dict(row) if row else {"project": project, "every_s": 0, "checked_at": 0, "status": ""}

    def set_watch(self, project: str, every_s: float) -> None:
        with connect(self.db_path) as db:
            db.execute("INSERT INTO watches (project, every_s) VALUES (?,?) ON CONFLICT(project) DO UPDATE SET every_s=excluded.every_s",
                       (project, every_s))

    def set_status(self, project: str, text: str, done: bool = False) -> None:
        with connect(self.db_path) as db:
            db.execute("INSERT INTO watches (project, every_s) VALUES (?,0) ON CONFLICT(project) DO NOTHING", (project,))
            db.execute("UPDATE watches SET status=?, checked_at=CASE WHEN ? THEN ? ELSE checked_at END WHERE project=?",
                       (text, done, time.time(), project))

    def due(self, now: float) -> list[str]:
        with connect(self.db_path) as db:
            return [r["project"] for r in db.execute(
                "SELECT project FROM watches WHERE every_s>0 AND (status='' OR status LIKE 'failed%') AND checked_at+every_s<=?", (now,))]

    def store(self, project: str, name: str, module: str, old: str, new: str, outcome: str, before: int, after: int, blocking: list[dict],
              last_same: str = "", first_different: str = "", together: dict | None = None) -> None:
        with connect(self.db_path) as db:
            db.execute("INSERT OR REPLACE INTO upgrades VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)", (
                project, name, module, old, new, outcome, before, after, json.dumps(group(blocking)[:8]), last_same, first_different,
                time.time(), json.dumps(together or {})))

    def forget(self, project: str, dependency: str) -> None:
        with connect(self.db_path) as db:
            db.execute("DELETE FROM upgrades WHERE project=? AND dependency=?", (project, dependency))

    def keep_watching(self, pause_s: float = 600) -> None:
        """Scan watched projects when they are due. Runs in its own thread."""
        while True:
            for project in self.due(time.time()):
                self.scan(project, scheduled=True)
                self.after_scheduled(project)
            time.sleep(pause_s)

    def _news(self, project: str) -> set[str]:
        """What a person should hear about: risky upgrades and known vulnerabilities."""
        risky = {f"{u['dependency']} {u['to_version']} {u['outcome']}" for u in self.results(project) if u["outcome"] in (BREAKS, SILENT)}
        return risky | {f"{name} has {a['id']}{' (' + a['severity'] + ')' if a['severity'] else ''}" for name, found in self.vulnerable(project).items() for a in found}

    def scan(self, project: str, again: bool = False, scheduled: bool = False) -> None:
        """Check every direct dependency with a release that was not checked yet, or all of them again."""
        with self.running:  # one scan at a time, so that migrations keep their share of the machine
            started, before = time.time(), self._news(project)
            try:
                self._scan(project, again)
                self.set_status(project, "", done=True)
                new = sorted(self._news(project) - before)
                self.activity.note("Dependency scan", project, "; ".join(new) or "nothing new", scheduled, seconds=time.time() - started, alert=scheduled and bool(new))
            except Exception as exc:
                reason = f"failed: {type(exc).__name__}: {exc}"[:300]
                self.set_status(project, reason, done=True)
                self.activity.note("Dependency scan", project, reason, scheduled, failed=True, seconds=time.time() - started, alert=scheduled)

    def _scan(self, project: str, again: bool) -> None:
        self.set_status(project, "recording current behavior")
        root = self.projects / project
        files = read_files(root / "repo")
        original = Original(json.loads((root / "fixture.json").read_text()), files, json.loads((root / "corpus.json").read_text()))
        check = original.check

        with connect(self.db_path) as db:
            known = {r["dependency"]: (r["from_version"], r["to_version"]) for r in db.execute("SELECT * FROM upgrades WHERE project=?", (project,))}
        new = False
        for name in runtime_names(files):
            package = original.packages.get(name)
            if package:
                self._look_up(project, name, package["version"])
            newer = between(releases(name, original.python), package["version"], "99999") if package else []
            if not newer or not again and known.get(name) == (package["version"], newer[-1]):
                continue
            new = True
            self.set_status(project, f"checking {name} {newer[-1]}")
            row = {"last_same": "", "first_different": ""}
            try:
                outcome, after, blocking = check(name, newer[-1])
                if outcome in (BREAKS, SILENT):
                    self.set_status(project, f"finding the release of {name} that changed")
                    row["last_same"], row["first_different"] = first_different(newer, lambda v: check(name, v)[0] in (BREAKS, SILENT))
            except RuntimeError as exc:
                outcome, after, blocking = UNKNOWN, 0, []
                row["last_same"] = ""
                self.set_status(project, f"{name}: {exc}"[:200])
            self.store(project, name, (package.get("modules") or [name])[0], package["version"], newer[-1], outcome, original.passing, after, blocking, **row)
        if new:
            self._find_companions(project, original)

    def _find_companions(self, project: str, original: Original) -> None:
        """Some upgrades only work together with others, often because packages were built for each other.

        Find the smallest set of other upgrades that makes one safe.
        """
        found = self.results(project)
        risky = {u["dependency"]: u for u in found if u["outcome"] in (BREAKS, SILENT)}
        open_ones = [u for u in risky.values() if not u["together"]]
        if not open_ones:
            return
        declared = {re.sub(r"[-_.]+", "-", re.match(r"[\w.-]+", r)[0]).lower() for r in original.spec.get("environment", {}).get("requirements", [])}
        others = {u["dependency"]: u["to_version"] for u in found if u["dependency"] not in risky}
        for name in sorted((declared - others.keys() - risky.keys()) & original.packages.keys()):  # packages that only the tests need
            if newer := between(releases(name, original.python), original.packages[name]["version"], "99999"):
                others[name] = newer[-1]
        for u in open_ones:
            self.set_status(project, f"trying {u['dependency']} together with others")

            def works(together: dict[str, str], u: dict = u) -> bool:
                try:
                    return original.check(u["dependency"], u["to_version"], together)[0] == SAFE
                except RuntimeError:  # these versions cannot be installed together
                    return False

            if not others or not works(others):
                continue
            needed = dict(others)
            for name in others:
                if works(fewer := {n: v for n, v in needed.items() if n != name}):
                    needed = fewer
            with connect(self.db_path) as db:
                db.execute("UPDATE upgrades SET together=? WHERE project=? AND dependency=?", (json.dumps(needed), project, u["dependency"]))
