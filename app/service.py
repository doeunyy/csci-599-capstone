"""Migration runs: start, survive restarts, and carry out human decisions."""
import hashlib
import json
import secrets
import shutil
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from langgraph.types import Command

from app.agent.graph import Migration
from app.db import connect
from app.execution.manifest import upgrade
from app.execution.patch import read_files, revision
from app.execution.patch_applier import ApplyError, apply_patch
from app.memory.experience_store import ExperienceStore
from app.security.approval_gate import ApprovalGate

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
        self.pool = ThreadPoolExecutor(max_workers=2)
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
            pending = upgrade(read_files(path / "repo"), spec["dependency"], spec["to_version"])
            out.append({**spec, "name": path.name, "migratable": bool(pending)})
        return out

    def list_runs(self) -> list[dict]:
        with connect(self.db_path) as db:
            return [dict(r) for r in db.execute("SELECT * FROM runs ORDER BY created_at DESC")]

    def get_run(self, run_id: str) -> dict:
        run = next((r for r in self.list_runs() if r["id"] == run_id), None)
        if run is None:
            raise RequestError("no such run")
        return run

    def _set_status(self, run_id: str, status: str, detail: str = "") -> None:
        with connect(self.db_path) as db:
            db.execute("UPDATE runs SET status=?, detail=? WHERE id=?", (status, detail, run_id))

    def start(self, project: str, notes: str = "") -> str:
        match = next((p for p in self.list_projects() if p["name"] == project), None)
        if match is None or not match["migratable"]:
            raise RequestError("unknown project, or already upgraded")
        if any(r["project"] == project and r["status"] in ("running", *REVIEWABLE) for r in self.list_runs()):
            raise RequestError("this project already has an open migration")
        run_id = f"{time.strftime('%Y%m%d-%H%M%S')}-{secrets.token_hex(3)}"
        with connect(self.db_path) as db:
            db.execute("INSERT INTO runs (id, project, status, created_at) VALUES (?,?,'running',?)", (run_id, project, time.time()))
        (self.runs / run_id).mkdir()
        (self.runs / run_id / "notes.txt").write_text(notes[:1000])
        self.pool.submit(self._execute, run_id, project)
        return run_id

    def _migration(self, run_id: str, project: str) -> Migration:
        root = self.projects / project
        run_dir = self.runs / run_id
        return Migration(root / "repo", json.loads((root / "fixture.json").read_text()),
                         json.loads((root / "corpus.json").read_text()), run_dir, self.memory,
                         (run_dir / "notes.txt").read_text())

    def _execute(self, run_id: str, project: str) -> None:
        try:
            self._set_status(run_id, self._migration(run_id, project).run(self.db_path))
        except Exception as exc:  # surface any failure to the user instead of leaving the run "running"
            self._set_status(run_id, "error", f"{type(exc).__name__}: {exc}"[:500])

    def review(self, run_id: str) -> dict:
        """The frozen patch plus a one-time token valid only for exactly this patch and revision."""
        run = self.get_run(run_id)
        raw = (self.runs / run_id / "patch.json").read_bytes()
        patch, sha = json.loads(raw), hashlib.sha256(raw).hexdigest()
        token = None
        if run["status"] in REVIEWABLE and revision(self.projects / run["project"] / "repo") == patch["base_revision"]:
            token = self.gate.issue(run_id, sha, patch["base_revision"])
        return {"diff": patch["diff"], "sha256": sha, "token": token, "tests": patch.get("tests", [])}

    def decide(self, run_id: str, token: str, approve: bool, tests_confirmed: bool = False) -> None:
        run = self.get_run(run_id)
        if run["status"] not in REVIEWABLE:
            raise RequestError("this run is not awaiting approval")
        repo, patch_file = self.projects / run["project"] / "repo", self.runs / run_id / "patch.json"
        sha = hashlib.sha256(patch_file.read_bytes()).hexdigest()
        if approve and json.loads(patch_file.read_bytes()).get("tests") and not tests_confirmed:
            raise RequestError("this patch changes tests: confirm that you reviewed them")
        self.gate.redeem(token, run_id, sha, revision(repo))
        migration = self._migration(run_id, run["project"])  # before applying: the workspace must already exist
        if approve:
            try:
                apply_patch(repo, patch_file, sha)
            except ApplyError as exc:
                self._set_status(run_id, "error", str(exc))
                raise RequestError(str(exc)) from exc
        status = "applied" if approve else "rejected"
        self.memory.set_review(run_id, "approved" if approve else "rejected")
        migration.run(self.db_path, Command(resume=status))
        self._set_status(run_id, status)

    def trace(self, run_id: str) -> list[dict]:
        path = self.runs / run_id / "trace.jsonl"
        return [json.loads(line) for line in path.read_text().splitlines()] if path.exists() else []
