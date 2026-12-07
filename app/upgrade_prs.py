"""Check upgrade pull requests, such as the ones Dependabot opens: does the project still behave the same?

Code from the pull request never runs. Only its version numbers are used, with the code of the branch it targets.
"""
import json
import re
import threading
import time
import tomllib
from pathlib import Path

import httpx
from packaging.requirements import InvalidRequirement, Requirement
from packaging.specifiers import SpecifierSet
from packaging.version import Version

from app.advisories import advisories
from app.db import connect
from app.execution.changes import group
from app.execution.manifest import MANIFESTS
from app.github import PullRequestRefused, Repository, plain
from app.importer import ImportRefused, fetch, requirement_strings, runtime_names, save
from app.packages import releases
from app.scanner import BREAKS, SAFE, SILENT, TESTS_ONLY, UNKNOWN, Original, Scanner

SCHEMA = """
CREATE TABLE IF NOT EXISTS upgrade_prs (
    repository TEXT NOT NULL, number INTEGER NOT NULL, head TEXT NOT NULL, base TEXT NOT NULL, upgrades TEXT NOT NULL, outcome TEXT NOT NULL,
    detail TEXT NOT NULL, changes TEXT NOT NULL, tests_before INTEGER NOT NULL, tests_after INTEGER NOT NULL, inputs INTEGER NOT NULL,
    different INTEGER NOT NULL, comment INTEGER NOT NULL DEFAULT 0, checked_at REAL NOT NULL, fixes TEXT NOT NULL DEFAULT '[]', PRIMARY KEY (repository, number)
);
CREATE TABLE IF NOT EXISTS watched_repositories (
    repository TEXT PRIMARY KEY, project TEXT NOT NULL, every_s REAL NOT NULL, checked_at REAL NOT NULL DEFAULT 0, status TEXT NOT NULL DEFAULT ''
)"""
LOCKS = re.compile(r"(^|/)(poetry|uv|pdm)\.lock$")
HOUR_S = 3600
HEADLINE = {SAFE: "no behavior change found", SILENT: "behavior changes, although all tests pass", BREAKS: "tests break",
            TESTS_ONLY: "all tests pass, but no compared call uses the package", UNKNOWN: "could not be checked"}


class NotAnUpgrade(Exception):
    """The pull request does something other than raising versions of packages the project already uses."""


def _normal(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()


def _locked(files: dict[str, str]) -> dict[str, str]:
    return {_normal(p["name"]): p["version"] for path, text in files.items() if LOCKS.search(path)
            for p in tomllib.loads(text).get("package", []) if "version" in p}


def _limits(files: dict[str, str]) -> dict[str, str]:
    found = {}
    for text in requirement_strings(files, runtime_only=True):
        try:
            req = Requirement(text)
        except InvalidRequirement:
            continue
        found.setdefault(_normal(req.name), str(req.specifier))
    return found


def version_changes(before: dict[str, str], after: dict[str, str], python: str) -> dict[str, tuple[str, str]]:
    """Runtime packages a pull request upgrades: (version before or "" when not pinned, version after)."""
    if runtime_names(after) != runtime_names(before):
        raise NotAnUpgrade("it adds or removes a package")  # this is how a look-alike package would arrive
    old_lock, new_lock, old, new = _locked(before), _locked(after), _limits(before), _limits(after)
    found = {}
    for name in runtime_names(after):
        if name in new_lock and name in old_lock:
            if new_lock[name] != old_lock[name]:
                found[name] = (old_lock[name], new_lock[name])
        elif old.get(name, "") != new.get(name, ""):
            allowed = [v for v in releases(name, python) if v in SpecifierSet(new[name])]
            if allowed:
                found[name] = (old[name][2:] if re.fullmatch(r"==[\w.]+", old[name]) else "", allowed[-1])
    if not found:
        raise NotAnUpgrade("it upgrades no package that the application itself uses")
    return found


def _known(name: str, version: str) -> list[dict]:
    try:
        return advisories(name, version)
    except (httpx.HTTPError, ValueError):  # the behavior matters more than a complete answer
        return []


def comment_text(check: dict) -> str:
    """What the maintainer reads. Built from the results; text from the repository is reduced to plain characters."""
    upgrades = ", ".join(f"{plain(n)} {plain(old)} to {plain(new)}" for n, (old, new) in check["upgrades"].items())
    lines = [f"**TraceLock: {HEADLINE[check['outcome']]}**" + (f" ({upgrades})" if upgrades else ""), ""]
    if check["outcome"] == UNKNOWN:
        return "\n".join([*lines, f"Reason: {plain(check['detail'])}"])
    lines += ["| Check | Before | After |", "|---|---|---|", f"| Passing tests | {check['tests_before']} | {check['tests_after']} |",
              f"| Inputs that behave differently, of {check['inputs']} compared | | {check['different']} |", ""]
    if check["fixes"]:
        lines += [f"**Known vulnerabilities removed: {len(check['fixes'])}.** {', '.join(plain(i) for i in check['fixes'][:8])}", ""]
    for c in check["changes"][:6]:
        field = f" (field {plain(c['field'])})" if c["field"] else ""
        before, after = (plain(_result(c["example"][k])) for k in ("before", "after"))
        lines.append(f"- {plain(c['text'])}{field}, {len(c['differences'])} results. Example: {before} becomes {after}")
    return "\n".join([*lines, "", "The comparison covers the calls that the tests make and inputs derived from them. It is evidence, not a proof."])


def _result(value) -> str:
    """The part of an observation that says what happened."""
    if isinstance(value, dict) and "exception" in value:
        value = value["exception"] or value["output"]
    return value if isinstance(value, str) else json.dumps(value)


def compare_versions(spec: dict, files: dict[str, str], changes: dict[str, tuple[str, str]], calls: list[dict]) -> tuple[dict, Original, list[dict]]:
    """Run the same code with the versions before and after. Returns the result, the original behavior and all differences."""
    spec["environment"]["extra"] = [f"{n}=={old}" for n, (old, _) in changes.items() if old and n != spec.get("dependency")]
    if changes.get(spec.get("dependency"), ("",))[0]:
        spec["from_version"] = changes[spec["dependency"]][0]
    original = Original(spec, files, calls)
    (name, (_, version)), *others = changes.items()
    outcome, passing, blocking = original.check(name, version, {n: new for n, (_, new) in others})
    installed = {n: original.packages[n]["version"] for n in changes}
    return {"upgrades": {n: (installed[n], new) for n, (_, new) in changes.items()}, "outcome": outcome, "changes": group(blocking)[:8], "detail": "",
            "tests_before": original.passing, "tests_after": passing, "inputs": len(original.baseline), "different": len({d["case"] for d in blocking}),
            "fixes": [a["id"] for n, (_, new) in changes.items() for a in _known(n, installed[n]) if a["fixed"] and Version(a["fixed"]) <= Version(new)]}, original, blocking


class PullRequests:
    def __init__(self, db_path: Path, projects: Path, scanner: Scanner, token: str = ""):
        self.db_path, self.projects, self.scanner, self.token, self.running = db_path, projects, scanner, token, threading.Lock()
        with connect(db_path) as db:
            for statement in SCHEMA.split(";"):
                db.execute(statement)
            if "fixes" not in {r["name"] for r in db.execute("PRAGMA table_info(upgrade_prs)")}:  # created by an earlier version
                db.execute("ALTER TABLE upgrade_prs ADD COLUMN fixes TEXT NOT NULL DEFAULT '[]'")
            db.execute("UPDATE watched_repositories SET status=''")  # a check interrupted by a restart runs again when due

    def results(self, repository: str) -> list[dict]:
        with connect(self.db_path) as db:
            rows = [dict(r) for r in db.execute("SELECT * FROM upgrade_prs WHERE repository=? ORDER BY number DESC", (repository,))]
        return [{**r, "upgrades": json.loads(r["upgrades"]), "changes": json.loads(r["changes"]), "fixes": json.loads(r["fixes"])} for r in rows]

    def watch(self, repository: str) -> dict:
        with connect(self.db_path) as db:
            row = db.execute("SELECT * FROM watched_repositories WHERE repository=?", (repository,)).fetchone()
        return dict(row) if row else {"repository": repository, "every_s": 0, "checked_at": 0, "status": ""}

    def set_watch(self, repository: str, project: str, every_s: float) -> None:
        with connect(self.db_path) as db:
            db.execute("INSERT INTO watched_repositories (repository, project, every_s) VALUES (?,?,?) "
                       "ON CONFLICT(repository) DO UPDATE SET every_s=excluded.every_s", (repository, project, every_s))

    def _status(self, repository: str, text: str, done: bool = False) -> None:
        with connect(self.db_path) as db:
            db.execute("UPDATE watched_repositories SET status=?, checked_at=CASE WHEN ? THEN ? ELSE checked_at END WHERE repository=?",
                       (text, done, time.time(), repository))

    def keep_watching(self, pause_s: float = 300) -> None:
        """Check watched repositories when they are due, and comment. Runs in its own thread."""
        while True:
            with connect(self.db_path) as db:
                due = [dict(r) for r in db.execute("SELECT * FROM watched_repositories WHERE every_s>0 AND (status='' OR status LIKE 'failed%') AND checked_at+every_s<=?", (time.time(),))]
            for w in due:
                self.check_all(w["repository"], w["project"], comment=True, scheduled=True)
            time.sleep(pause_s)

    def check_all(self, repository: str, project: str, comment: bool = False, scheduled: bool = False) -> None:
        """Check every open pull request that only changes versions and was not checked since its last commit."""
        with self.running:
            if not self.watch(repository).get("project"):
                self.set_watch(repository, project, 0)
            self._status(repository, "looking for upgrade pull requests")
            started, news, log = time.time(), [], self.scanner.activity
            try:
                github = Repository(repository, self.token)
                done = {c["number"]: c for c in self.results(repository)}
                pulls = github.call("GET", "/pulls?state=open&per_page=50")
                for pull in pulls:
                    number, head = pull["number"], pull["head"]["sha"]
                    if number not in done or done[number]["head"] != head:
                        paths = [f["filename"] for f in github.call("GET", f"/pulls/{number}/files?per_page=100")]
                        if not all(MANIFESTS.search(p) or LOCKS.search(p) for p in paths):
                            continue  # not an upgrade but a change by a developer
                        self._status(repository, f"checking pull request {number}")
                        self._save(repository, number, self._check(github, pull, paths, project), done.get(number, {}).get("comment", 0))
                        news.append(f"pull request {number}: {HEADLINE[next(c for c in self.results(repository) if c['number'] == number)['outcome']]}")
                    if comment and self._news(repository, number, done.get(number), head):
                        self.comment(repository, number)
                gone = done.keys() - {p["number"] for p in pulls}
                with connect(self.db_path) as db:
                    db.executemany("DELETE FROM upgrade_prs WHERE repository=? AND number=?", [(repository, n) for n in gone])
                self._status(repository, "", done=True)
                log.note("Pull request check", project, "; ".join(news) or "nothing new", scheduled, seconds=time.time() - started, alert=scheduled and bool(news))
            except Exception as exc:
                reason = f"failed: {type(exc).__name__}: {exc}"[:300]
                self._status(repository, reason, done=True)
                log.note("Pull request check", project, reason, scheduled, failed=True, seconds=time.time() - started, alert=scheduled)

    def _news(self, repository: str, number: int, earlier: dict | None, head: str) -> bool:
        """Maintainers only hear about results, and once per commit."""
        result = next(c for c in self.results(repository) if c["number"] == number)
        return result["outcome"] != UNKNOWN and (not earlier or earlier["head"] != head or not earlier["comment"])

    def _check(self, github: Repository, pull: dict, paths: list[str], project: str) -> dict:
        base, head = pull["base"]["sha"], pull["head"]["sha"]
        found = {"head": head, "base": base, "upgrades": {}, "outcome": UNKNOWN, "detail": "", "changes": [], "tests_before": 0, "tests_after": 0,
                 "inputs": 0, "different": 0, "fixes": []}
        try:
            spec, files = fetch(f"https://github.com/{github.name}", base)
            before = {**files, **{p: t for p in paths if (t := github.text(p, base)) is not None}}
            after = {**before, **{p: github.text(p, head) or "" for p in paths}}
            found["upgrades"] = changes = version_changes(before, after, spec["environment"]["python"])
            result, original, blocking = compare_versions(spec, files, changes, json.loads((self.projects / project / "corpus.json").read_text()))
            found |= result
            if found["outcome"] in (BREAKS, SILENT):  # so that a person can start a migration to exactly these versions
                (name, (old, version)), *others = found["upgrades"].items()
                if not (self.projects / spec["name"]).exists():
                    save(spec, files, self.projects)
                self.scanner.store(spec["name"], name, (original.packages[name].get("modules") or [name])[0], old, version, found["outcome"],
                                   found["tests_before"], found["tests_after"], blocking, together={n: new for n, (_, new) in others})
                found["detail"] = spec["name"]
        except (NotAnUpgrade, ImportRefused, PullRequestRefused, RuntimeError, KeyError) as exc:
            found["detail"] = str(exc)[:300]
        return found

    def _save(self, repository: str, number: int, c: dict, comment: int) -> None:
        with connect(self.db_path) as db:
            db.execute("INSERT OR REPLACE INTO upgrade_prs VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", (
                repository, number, c["head"], c["base"], json.dumps(c["upgrades"]), c["outcome"], c["detail"], json.dumps(c["changes"]),
                c["tests_before"], c["tests_after"], c["inputs"], c["different"], comment, time.time(), json.dumps(c["fixes"])))

    def comment(self, repository: str, number: int) -> None:
        """Write the result under the pull request. A later result replaces the earlier comment."""
        check = next((c for c in self.results(repository) if c["number"] == number), None)
        if check is None or not self.token:
            raise PullRequestRefused("no such pull request" if self.token else "set GITHUB_TOKEN in .env to comment on pull requests")
        github, body = Repository(repository, self.token), comment_text(check)
        if check["comment"]:
            github.call("PATCH", f"/issues/comments/{check['comment']}", body=body)
            return
        posted = github.call("POST", f"/issues/{number}/comments", body=body)["id"]
        with connect(self.db_path) as db:
            db.execute("UPDATE upgrade_prs SET comment=? WHERE repository=? AND number=?", (posted, repository, number))
