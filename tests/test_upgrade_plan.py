"""Which upgrades belong together is found by trying them. The sandbox is replaced; the service and its database are real."""
import json
import time
from concurrent.futures import ThreadPoolExecutor

import pytest

from app import service as service_module
from app.service import RequestError, Service
from app.upgrade_plan import largest, make_plan


def upgrade(name, outcome="safe", different=0, advisories=(), together=None):
    return {"dependency": name, "to_version": "2", "outcome": outcome, "advisories": list(advisories), "together": together or {},
            "changes": [{"differences": ["d"] * different}]}


def test_the_largest_working_group_is_found_with_few_trials():
    tried = []

    def fits(packages):
        tried.append(packages)
        return not {"c", "f"} <= packages.keys()  # these two conflict

    found = largest([{n: "2"} for n in "abcdefgh"], {}, fits)
    assert found.keys() == set("abcdegh") and len(tried) <= 8


def test_risky_upgrades_become_steps_of_their_own():
    found = [upgrade("quiet"), upgrade("helped", "breaks tests", together={"helper": "3"}), upgrade("silent", "changes behavior silently", 9),
             upgrade("small", "breaks tests", 1), upgrade("urgent", "breaks tests", 50, ["CVE-1"]), upgrade("gone", "could not be checked")]
    steps, left_out = make_plan(found, lambda packages: not {"silent", "small", "urgent"} & packages.keys())
    assert [(list(s["packages"]), s["agent"]) for s in steps] == [
        (["quiet", "helped", "helper"], False), (["urgent"], True), (["small"], True), (["silent"], True)]
    assert left_out == {"gone": "could not be checked"}


@pytest.fixture
def service(tmp_path, monkeypatch):
    root = tmp_path / "projects" / "shop"
    (root / "repo").mkdir(parents=True)
    (root / "repo" / "requirements.txt").write_text("a==1\nb==1\nc==1\n")
    (root / "fixture.json").write_text(json.dumps({"name": "shop", "editable": ["shop/"], "environment": {}, "source": "https://github.com/me/shop/tree/" + "a" * 40}))
    (root / "corpus.json").write_text("[]")
    monkeypatch.setattr(service_module.sandbox, "installed", lambda env: {
        **{n: {"version": "1", "modules": [n]} for n in "abc"}, **{p.split("==")[0]: {"version": p.split("==")[1], "modules": []} for p in env.get("extra", [])}})
    monkeypatch.setattr(Service, "_execute", lambda self, run_id, project, command=None: self._set_status(run_id, "awaiting_approval"))
    made = Service(tmp_path)
    steps, left_out = make_plan([upgrade("a"), upgrade("b"), upgrade("c", "breaks tests")], lambda packages: "c" not in packages)
    made.plans._save({"project": "shop", "steps": steps, "left_out": left_out, "pull_request": "", "created_at": 0})
    return made


def finish(service, run_id, status):
    service.pool.shutdown()
    run = service.get_run(run_id)
    (service.runs / run_id / "patch.json").write_text(json.dumps({"files": {f"{run_id}.py": "", "requirements.txt": run_id}, "tests": []}))
    service._set_status(run_id, status)
    if status == "applied":
        service._use_new_version(run)
    service.pool = service_module.ThreadPoolExecutor(1)
    service._after("shop", status)


def test_each_step_starts_after_the_decision_about_the_one_before(service, monkeypatch):
    first = service.continue_plan("shop")
    assert service.run_spec(service.get_run(first))["together"] == {"b": "2"}
    assert service.continue_plan("shop") == ""  # the first step is still open
    finish(service, first, "applied")
    second = service.plans.get("shop")["steps"][1]["run_id"]
    spec = service.run_spec(service.get_run(second))
    assert spec["dependency"] == "c" and {"a==2", "b==2"} <= set(spec["environment"]["extra"])  # builds on the first step
    finish(service, second, "applied")
    opened = {}
    monkeypatch.setattr(service_module, "open_pull_request", lambda token, source, patch, branch, title, body: opened.update(patch=patch, title=title) or "https://pull")
    assert service.open_plan_pull_request("shop") == "https://pull"
    assert opened["title"] == "Upgrade 3 dependencies"
    assert opened["patch"]["files"] == {f"{first}.py": "", f"{second}.py": "", "requirements.txt": second}
    with pytest.raises(RequestError):
        service.open_plan_pull_request("shop")


def test_a_rejected_step_does_not_stop_the_plan(service):
    finish(service, service.continue_plan("shop"), "rejected")
    assert service.plans.get("shop")["steps"][1]["run_id"]


def vulnerable(service, outcome="safe", last_same="", severity="high"):
    service.scanner.store("shop", "a", "a", "1", "3", outcome, 3, 3, [], last_same, "3" if last_same else "")
    with service_module.connect(service.db_path) as db:
        db.execute("INSERT OR REPLACE INTO advisories VALUES ('shop','a','1',?)", (json.dumps([{"id": "CVE-1", "source": "x", "summary": "", "severity": severity, "fixed": "2"}]),))


def test_an_upgrade_that_removes_vulnerabilities_is_prepared_once(service):
    assert service.prepare_secure_upgrade("shop") == ""  # nothing known
    vulnerable(service)
    run_id = service.prepare_secure_upgrade("shop")
    assert service.run_spec(service.get_run(run_id))["automatic"] and service.prepare_secure_upgrade("shop") == ""  # waits for the reviewer
    service._set_status(run_id, "rejected")
    assert service.prepare_secure_upgrade("shop") == ""  # the reviewer said no


def test_only_the_part_that_changes_nothing_is_prepared(service):
    vulnerable(service, "breaks tests")
    assert service.prepare_secure_upgrade("shop") == ""  # needs the agent, so a person starts it
    vulnerable(service, "breaks tests", "2")
    assert service.run_spec(service.get_run(service.prepare_secure_upgrade("shop")))["to_version"] == "2"


def test_only_the_latest_approved_patch_can_be_undone(service, monkeypatch):
    monkeypatch.setattr(Service, "_migration", lambda self, run_id, project: type("Done", (), {"run": lambda *_: "applied"})())
    monkeypatch.setattr(Service, "_after", lambda *_: None)
    root = service.projects / "shop"

    def approve(version, files):
        run_id = service._launch("shop", {**service._spec("shop"), "dependency": "a", "from_version": "1", "to_version": version, "module": "a"})
        service.pool.shutdown()
        service.pool = service_module.ThreadPoolExecutor(1)
        (service.runs / run_id / "patch.json").write_text(json.dumps({"base_revision": service_module.revision(root / "repo"), "diff": "", "files": files, "tests": []}))
        service.decide(run_id, service.review(run_id)["token"], True)
        return run_id

    start = service_module.read_files(root / "repo"), (root / "fixture.json").read_text()
    first = approve("2", {"requirements.txt": "a==2", "new/a.py": "x = 1"})
    between = service_module.read_files(root / "repo")
    second = approve("3", {"requirements.txt": "a==3"})
    with pytest.raises(RequestError):
        service.undo(first)
    service.undo(second)
    assert service_module.read_files(root / "repo") == between and service.get_run(second)["status"] == "undone"
    service.undo(first)
    assert (service_module.read_files(root / "repo"), (root / "fixture.json").read_text()) == start


def test_two_starts_at_the_same_moment_open_one_run(service, monkeypatch):
    check = Service.has_open_run

    def slow_check(self, project):
        found = check(self, project)
        time.sleep(0.1)
        return found

    monkeypatch.setattr(Service, "has_open_run", slow_check)
    spec = {"dependency": "a", "to_version": "2"}
    with ThreadPoolExecutor(2) as pool:
        results = [f.exception() for f in [pool.submit(service._launch, "shop", spec) for _ in range(2)]]
    assert sorted(type(r) for r in results if r) == [RequestError] and len(service.list_runs()) == 1
