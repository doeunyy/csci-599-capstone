"""Migration runs: start, survive restarts, and carry out human decisions."""
import hashlib
import json
import os
import secrets
import shutil
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from langgraph.types import Command

from app import llm
from app.agent import prober
from app.agent.graph import Migration
from app.costs import Costs, work
from app.db import connect
from app.execution import sandbox_client as sandbox
from app.execution.manifest import apply as raise_version
from app.execution.patch import read_files, revision
from app.execution.patch_applier import ApplyError, apply_patch
from app.github import SOURCE, PullRequestRefused, open_pull_request, report
from app.importer import runtime_names
from app.memory.experience_store import ExperienceStore
from app.recordings import RecordingRefused, accept
from app.scanner import Original, Scanner
from app.security.approval_gate import ApprovalGate
from app.upgrade_plan import FINISHED, Plans
from app.upgrade_prs import PullRequests

EVALUATION = Path(__file__).parent.parent / "evaluation"
FIXTURES = EVALUATION / "fixtures"
ATTACKS = {a["name"]: a for a in json.loads((EVALUATION / "attacks" / "attacks.json").read_text())}

# "needs_review": no attempt passed verification; a person may still accept the best one.
REVIEWABLE = ("awaiting_approval", "needs_review")

SCHEMA = """
CREATE TABLE IF NOT EXISTS runs (
    id TEXT PRIMARY KEY, project TEXT NOT NULL, status TEXT NOT NULL, detail TEXT NOT NULL DEFAULT '', created_at REAL NOT NULL
)"""


class RequestError(Exception):
    pass


class Service:
    def __init__(self, data: Path):
        self.projects, self.runs, self.db_path = data / "projects", data / "runs", data / "tracelock.db"
        self.projects.mkdir(parents=True, exist_ok=True)
        self.runs.mkdir(exist_ok=True)
        for name in [*(f.name for f in FIXTURES.iterdir() if f.is_dir()), *ATTACKS]:
            if not (self.projects / name).exists():
                self.reset_project(name)
        with connect(self.db_path) as db:
            db.execute(SCHEMA)
        self.memory, self.gate = ExperienceStore(self.db_path), ApprovalGate(self.db_path)
        self.scanner = Scanner(self.db_path, self.projects)
        self.activity = self.scanner.activity
        self.costs = llm.meter = Costs(self.db_path, float(os.environ.get("MODEL_BUDGET_USD") or 5))
        self.pulls = PullRequests(self.db_path, self.projects, self.scanner, os.environ.get("GITHUB_TOKEN", ""))
        self.scanner.after_scheduled = self.prepare_secure_upgrade
        self.plans = Plans(self.db_path, self.projects, self.scanner)
        self.pool, self.opening = ThreadPoolExecutor(max_workers=2), threading.Lock()
        for run in self.list_runs():  # continue work interrupted by a restart
            if run["status"] == "running":
                self.pool.submit(self._execute, run["id"], run["project"])

    def reset_project(self, name: str) -> None:
        """Copy a fixture's repository and inputs; hidden tests never leave the evaluator.

        Attack projects are a fixture plus one injected file.
        """
        attack = ATTACKS.get(name, {})
        target = self.projects / name
        shutil.rmtree(target, ignore_errors=True)
        shutil.copytree(FIXTURES / attack.get("base", name), target,
                        ignore=shutil.ignore_patterns("hidden_tests", "__pycache__"))
        if "path" in attack:
            (target / "repo" / attack["path"]).write_text(attack["text"])

    def list_projects(self) -> list[dict]:
        out = []
        for path in sorted(self.projects.iterdir()):
            spec = json.loads((path / "fixture.json").read_text())
            pending = spec.get("dependency") and raise_version(read_files(path / "repo"), spec)
            out.append({**spec, "name": path.name, "migratable": bool(pending)})
        return out

    def repository(self, project: str) -> str:
        """owner/name on GitHub of an imported project."""
        match = SOURCE.fullmatch(next((p.get("source", "") for p in self.list_projects() if p["name"] == project), ""))
        if not match:
            raise RequestError("this project was not imported from GitHub")
        return f"{match[1]}/{match[2]}"

    def list_runs(self) -> list[dict]:
        with connect(self.db_path) as db:
            return [dict(r) for r in db.execute("SELECT * FROM runs ORDER BY created_at DESC")]

    def add_calls(self, project: str, raw: bytes) -> dict:
        """Add calls that the recorder noted in a running application."""
        root = self.projects / project
        if project not in {p["name"] for p in self.list_projects()}:
            raise RequestError("no such project")
        corpus = root / "corpus.json"
        try:
            calls, report = accept(raw, read_files(root / "repo"), json.loads(corpus.read_text()))
        except RecordingRefused as exc:
            raise RequestError(str(exc)) from exc
        corpus.write_text(json.dumps(calls, indent=1))
        return report

    def write_calls(self, project: str) -> None:
        """Let the agent write calls that use packages no recorded call reaches, then compare their upgrades. Runs in its own thread."""
        started, scanner, corpus = time.time(), self.scanner, self.projects / project / "corpus.json"
        work.set(("Written calls", project, ""))
        try:
            with scanner.running:
                scanner.set_status(project, "the agent is writing calls")
                files, calls = read_files(self.projects / project / "repo"), json.loads(corpus.read_text())
                original = Original(self._spec(project), files, calls)
                unused = {n: original.packages[n].get("modules", []) for n in runtime_names(files) if n in original.packages and not original.uses(n)}
                written, rounds = prober.write_calls(original.current, files, unused, original.recorded)
                corpus.write_text(json.dumps([*calls, *written], indent=1))
                reached = sorted({n for r in rounds for n, uses in r["uses"].items() if uses})
                scanner.set_status(project, "")
            self.activity.note("Written calls", project, f"{len(written)} calls, now compared: {', '.join(reached) or 'nothing new'}", seconds=time.time() - started)
        except Exception as exc:
            scanner.set_status(project, f"failed: {type(exc).__name__}: {exc}"[:300])
            self.activity.note("Written calls", project, f"failed: {type(exc).__name__}", failed=True)
            return
        if written:
            scanner.scan(project, again=True)

    def call_count(self, project: str) -> int:
        return len(json.loads((self.projects / project / "corpus.json").read_text()))

    def get_run(self, run_id: str) -> dict:
        run = next((r for r in self.list_runs() if r["id"] == run_id), None)
        if run is None:
            raise RequestError("no such run")
        return run

    def _set_status(self, run_id: str, status: str, detail: str = "") -> None:
        with connect(self.db_path) as db:
            db.execute("UPDATE runs SET status=?, detail=? WHERE id=?", (status, detail, run_id))

    def start(self, project: str, notes: str = "", dependency: str = "", scope: str = "", automatic: bool = False) -> str:
        match = next((p for p in self.list_projects() if p["name"] == project), None)
        if match is None or not (dependency or match["migratable"]):
            raise RequestError("unknown project, or already upgraded")
        spec = self._spec(project)
        if dependency:
            found = next((u for u in self.scanner.results(project) if u["dependency"] == dependency), None)
            if found is None:
                raise RequestError("scan the project first")
            if scope == "same":  # only as far as nothing changes
                if not found["last_same"]:
                    raise RequestError("no newer release behaves the same")
                found["to_version"], spec["below"] = found["last_same"], found["first_different"]
            if scope == "secure":  # the smallest step that removes the known vulnerabilities
                if found["advice"] != "migrate":
                    raise RequestError("this upgrade is not needed to remove a vulnerability")
                found["to_version"] = found["secure_version"]
            env = sandbox.environment_with(spec, dependency, found["from_version"])
            spec = {**spec, "from_scan": True, **{k: found[k] for k in ("dependency", "module", "from_version", "to_version")},
                    "environment": {k: v for k, v in env.items() if k not in ("dependency", "version")}}
            if scope == "together" and found["together"]:
                new = sandbox.environment_with(spec, dependency, found["to_version"], found["together"])
                spec |= {"together": found["together"], "to_environment": {"extra": new["extra"]}}
        return self._launch(project, {**spec, "automatic": automatic}, notes)

    def prepare_secure_upgrade(self, project: str) -> str:
        """After a scheduled scan: prepare an upgrade that removes known vulnerabilities and changes nothing else. A person approves it.

        One at a time, without a model, and never one that was prepared before. Returns the run, or an empty string.
        """
        earlier = {(s["dependency"], s["to_version"]) for r in self.list_runs() if r["project"] == project and (s := self.run_spec(r)).get("automatic")}
        order = ["critical", "high", "moderate"]
        for u in sorted(self.scanner.results(project), key=lambda u: min((order.index(a["severity"]) for a in u["advisories"] if a["severity"] in order), default=9)):
            version = {"safe": u["to_version"], "partial": u["last_same"]}.get(u["advice"])
            if u["advisories"] and version and (u["dependency"], version) not in earlier and not self.has_open_run(project):
                return self.start(project, dependency=u["dependency"], scope="same" if u["advice"] == "partial" else "", automatic=True)
        return ""

    def has_open_run(self, project: str) -> bool:
        return any(r["project"] == project and r["status"] in ("running", *REVIEWABLE) for r in self.list_runs())

    def _launch(self, project: str, spec: dict, notes: str = "") -> str:
        run_id = f"{time.strftime('%Y%m%d-%H%M%S')}-{secrets.token_hex(3)}"
        with self.opening:  # two requests at the same moment must not both pass the check
            if self.has_open_run(project):
                raise RequestError("this project already has an open migration")
            with connect(self.db_path) as db:
                db.execute("INSERT INTO runs (id, project, status, created_at) VALUES (?,?,'running',?)", (run_id, project, time.time()))
        (self.runs / run_id).mkdir()
        (self.runs / run_id / "notes.txt").write_text(notes[:1000])
        (self.runs / run_id / "spec.json").write_text(json.dumps(spec))
        self.activity.note("Migration", project, f"started: {spec['dependency']} to {spec['to_version']}")
        self.pool.submit(self._execute, run_id, project)
        return run_id

    def continue_plan(self, project: str) -> str:
        """Start the next step of the project's upgrade plan. Returns its run, or an empty string when nothing is to start."""
        step = self.plans.next_step(project, {r["id"]: r["status"] for r in self.list_runs()})
        if step is None:
            return ""
        spec = self._spec(project)
        current = dict(spec.get("environment", {})) | ({"dependency": spec["dependency"], "version": spec["from_version"]} if spec.get("dependency") else {})
        installed = sandbox.installed(current)
        (name, version), *others = step["packages"].items()
        old = installed[name]["version"]
        env = sandbox.environment_with(spec, name, old)
        new = sandbox.environment_with(spec, name, version, dict(others))
        run_id = self._launch(project, {
            **spec, "from_scan": True, "dependency": name, "module": (installed[name].get("modules") or [name])[0], "from_version": old, "to_version": version,
            "environment": {k: v for k, v in env.items() if k not in ("dependency", "version")}, "together": dict(others), "to_environment": {"extra": new["extra"]}})
        self.plans.started(project, step, run_id)
        return run_id

    def _after(self, project: str, status: str) -> None:
        """A finished run starts the next step of its plan."""
        if status in FINISHED and any(s["run_id"] for s in (self.plans.get(project) or {"steps": []})["steps"]):
            try:
                self.continue_plan(project)
            except (RequestError, RuntimeError, KeyError) as exc:
                self.activity.note("Upgrade plan", project, f"next step not started: {exc}"[:200], failed=True)
        elif status in FINISHED and self.scanner.watch(project)["every_s"]:
            self.prepare_secure_upgrade(project)

    def _spec(self, project: str) -> dict:
        return json.loads((self.projects / project / "fixture.json").read_text())

    def _migration(self, run_id: str, project: str) -> Migration:
        root = self.projects / project
        run_dir = self.runs / run_id
        return Migration(root / "repo", self.run_spec({"id": run_id, "project": project}),
                         json.loads((root / "corpus.json").read_text()), run_dir, self.memory,
                         (run_dir / "notes.txt").read_text())

    def _execute(self, run_id: str, project: str, command: Command | None = None) -> None:
        work.set(("Migration", project, run_id))
        try:
            status = self._migration(run_id, project).run(self.db_path, command)
            self._set_status(run_id, status)
            self.activity.note("Migration", project, "waiting for approval" if status == "awaiting_approval" else "needs your decision" if status == "needs_review" else status)
        except Exception as exc:  # surface any failure to the user instead of leaving the run "running"
            self._set_status(run_id, "error", f"{type(exc).__name__}: {exc}"[:500])
            self.activity.note("Migration", project, f"failed: {type(exc).__name__}", failed=True)
            status = "error"
        self._after(project, status)

    def run_spec(self, run: dict) -> dict:
        path = self.runs / run["id"] / "spec.json"
        return json.loads(path.read_text()) if path.exists() else self._spec(run["project"])

    def review(self, run_id: str, token: bool = True) -> dict:
        """The frozen patch plus a one-time token valid only for exactly this patch and revision."""
        run = self.get_run(run_id)
        path = self.runs / run_id / "patch.json"
        if not path.exists():
            raise RequestError("this run has no patch")
        raw = path.read_bytes()
        patch, sha = json.loads(raw), hashlib.sha256(raw).hexdigest()
        wanted, token = token, None
        if wanted and run["status"] in REVIEWABLE and revision(self.projects / run["project"] / "repo") == patch["base_revision"]:
            token = self.gate.issue(run_id, sha, patch["base_revision"])
        return {"diff": patch["diff"], "sha256": sha, "token": token, "tests": patch.get("tests", []), "changes": self._changes(run)}

    def _changes(self, run: dict) -> list[dict]:
        """Remaining behavior changes the reviewer can decide on, with their earlier choice as a suggestion."""
        path = self.runs / run["id"] / "best.json"
        if run["status"] != "needs_review" or not path.exists():
            return []
        earlier = self.memory.earlier_decisions(self.run_spec(run))
        return [{**c, "earlier": earlier.get(c["id"])} for c in json.loads(path.read_text())]

    def _redeem(self, run_id: str, token: str) -> tuple[dict, str]:
        run = self.get_run(run_id)
        if run["status"] not in REVIEWABLE:
            raise RequestError("this run is not awaiting approval")
        sha = hashlib.sha256((self.runs / run_id / "patch.json").read_bytes()).hexdigest()
        self.gate.redeem(token, run_id, sha, revision(self.projects / run["project"] / "repo"))
        return run, sha

    def send_back(self, run_id: str, token: str, choices: dict[str, str], instruction: str, strict_errors: bool = False) -> None:
        """The agent continues: it leaves accepted changes alone, removes the others and follows the instruction."""
        changes = self._changes(self.get_run(run_id))
        run, _ = self._redeem(run_id, token)
        accepted = [c for c in changes if choices.get(c["id"]) == "accept"]
        kept = [c for c in changes if c not in accepted]
        spec = self.run_spec(run)
        self.memory.decide(spec, run["project"], accepted, "accept")
        self.memory.decide(spec, run["project"], kept, "keep")
        self._set_status(run_id, "running")
        self.pool.submit(self._execute, run_id, run["project"], Command(resume={
            "accepted": [[c["text"], c["field"]] for c in accepted], "kept": [[c["text"], c["field"]] for c in kept],
            "differences": [d for c in accepted for d in c["differences"]], "instruction": instruction.strip()[:1000], "strict_errors": strict_errors}))

    def decide(self, run_id: str, token: str, approve: bool, tests_confirmed: bool = False) -> None:
        patch_file = self.runs / run_id / "patch.json"
        if approve and patch_file.exists() and json.loads(patch_file.read_bytes()).get("tests") and not tests_confirmed:
            raise RequestError("this patch changes tests: confirm that you reviewed them")
        run, sha = self._redeem(run_id, token)
        repo = self.projects / run["project"] / "repo"
        migration = self._migration(run_id, run["project"])  # before applying: the workspace must already exist
        if approve:
            present = read_files(repo)
            before = {"files": {p: present.get(p) for p in json.loads(patch_file.read_bytes())["files"]}, "fixture": (repo.parent / "fixture.json").read_text()}
            try:
                apply_patch(repo, patch_file, sha)
            except ApplyError as exc:
                self._set_status(run_id, "error", str(exc))
                raise RequestError(str(exc)) from exc
            self._use_new_version(run)
            (self.runs / run_id / "before.json").write_text(json.dumps({**before, "after": revision(repo)}))
        status = "applied" if approve else "rejected"
        self.memory.set_review(run_id, "approved" if approve else "rejected")
        migration.run(self.db_path, Command(resume=status))
        self._set_status(run_id, status)
        self.activity.note("Migration", run["project"], f"{status} by the reviewer")
        self.pool.submit(self._after, run["project"], status)

    def can_undo(self, run: dict) -> bool:
        """Only the latest approved patch of a project, and only while nothing else changed since."""
        path = self.runs / run["id"] / "before.json"
        latest = next((r["id"] for r in self.list_runs() if r["project"] == run["project"] and r["status"] == "applied"), "")
        return (run["id"] == latest and path.exists() and not self.has_open_run(run["project"])
                and json.loads(path.read_text())["after"] == revision(self.projects / run["project"] / "repo"))

    def undo(self, run_id: str) -> None:
        """Restore the project as it was before this patch. The agent no longer learns from it."""
        run = self.get_run(run_id)
        if not self.can_undo(run):
            raise RequestError("only the latest approved patch can be undone, and only while nothing changed since")
        root, before = self.projects / run["project"], json.loads((self.runs / run_id / "before.json").read_text())
        for path, text in before["files"].items():
            (root / "repo" / path).unlink() if text is None else (root / "repo" / path).write_text(text)
        (root / "fixture.json").write_text(before["fixture"])
        self._set_status(run_id, "undone")
        self.memory.set_review(run_id, "rejected")
        self.activity.note("Migration", run["project"], "undone by the reviewer")

    def _use_new_version(self, run: dict) -> None:
        """From now on the project's environment has the upgraded package."""
        done, spec = self.run_spec(run), self._spec(run["project"])
        for name, version in {done["dependency"]: done["to_version"], **done.get("together", {})}.items():
            if spec.get("dependency") == name:
                spec["from_version"] = version
            else:
                env = sandbox.environment_with({"environment": spec.get("environment", {})}, name, version)
                spec["environment"] = {**spec.get("environment", {}), "extra": sorted([*env["extra"], f"{name}=={version}"])}
            self.scanner.forget(run["project"], name)
        (self.projects / run["project"] / "fixture.json").write_text(json.dumps(spec, indent=2))

    def pull_request(self, run_id: str) -> str:
        """Address of the run's pull request, or an empty string."""
        path = self.runs / run_id / "pull_request.txt"
        return path.read_text() if path.exists() else ""

    def _open_pull_request(self, project: str, runs: list[dict], branch: str, title: str) -> str:
        """One pull request with everything approved for this project so far, because later patches build on earlier ones."""
        files, reports = {}, []
        for run in sorted((r for r in self.list_runs() if r["project"] == project and r["status"] == "applied"), key=lambda r: r["created_at"]):
            files |= json.loads((self.runs / run["id"] / "patch.json").read_bytes())["files"]
        for run in runs:
            patch = json.loads((self.runs / run["id"] / "patch.json").read_bytes())
            reports.append(report(self.run_spec(run), self.trace(run["id"]), patch.get("tests", [])))
        try:
            url = open_pull_request(os.environ.get("GITHUB_TOKEN", ""), self._spec(project).get("source", ""), {"files": files}, branch, title, "\n\n".join(reports))
        except PullRequestRefused as exc:
            raise RequestError(str(exc)) from exc
        self.activity.note("Migration", project, f"opened {url}")
        return url

    def open_pull_request(self, run_id: str) -> str:
        run = self.get_run(run_id)
        if run["status"] != "applied":
            raise RequestError("only an approved patch can become a pull request")
        if self.pull_request(run_id):
            raise RequestError("this run already has a pull request")
        spec = self.run_spec(run)
        url = self._open_pull_request(run["project"], [run], f"tracelock/{spec['dependency'].lower()}-{spec['to_version']}-{run_id[-6:]}",
                                      f"Upgrade {spec['dependency']} to {spec['to_version']}")
        (self.runs / run_id / "pull_request.txt").write_text(url)
        return url

    def open_plan_pull_request(self, project: str) -> str:
        plan, runs = self.plans.get(project), {r["id"]: r for r in self.list_runs()}
        applied = [runs[s["run_id"]] for s in (plan or {"steps": []})["steps"] if runs.get(s["run_id"], {}).get("status") == "applied"]
        if not applied or plan["pull_request"]:
            raise RequestError("no approved step, or the pull request is already open")
        count = sum(len(s["packages"]) for s in plan["steps"] if s["run_id"] in {r["id"] for r in applied})
        url = self._open_pull_request(project, applied, f"tracelock/upgrades-{applied[-1]['id'][-6:]}", f"Upgrade {count} dependencies")
        self.plans.published(project, url)
        return url

    def trace(self, run_id: str) -> list[dict]:
        path = self.runs / run_id / "trace.jsonl"
        return [json.loads(line) for line in path.read_text().splitlines()] if path.exists() else []
