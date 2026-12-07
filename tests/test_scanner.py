import json

import pytest

from app import scanner
from app.advisories import secure_version, summarize
from app.execution.manifest import apply
from app.scanner import BREAKS, SAFE, SILENT, TESTS_ONLY, Scanner, first_different


@pytest.mark.parametrize("changed_in, expected", [("1.2", ("1.1", "1.2")), ("1.1", ("", "1.1")), ("1.5", ("1.4", "1.5"))])
def test_the_release_that_changed_is_found(changed_in, expected):
    versions, asked = ["1.1", "1.2", "1.3", "1.4", "1.5"], []
    assert first_different(versions, lambda v: asked.append(v) or v >= changed_in) == expected
    assert len(asked) <= 3


@pytest.fixture
def scan(tmp_path, monkeypatch):
    repo = tmp_path / "shop" / "repo"
    repo.mkdir(parents=True)
    (repo / "requirements.txt").write_text("quiet==1.0\nloud==1.0\nfine==1.0\nunused==1.0\nnewest==9.0\n")
    (tmp_path / "shop" / "fixture.json").write_text(json.dumps({"name": "shop", "environment": {}}))
    (tmp_path / "shop" / "corpus.json").write_text(json.dumps([{"id": "a", "call": "shop.a:f", "args": []}]))
    checked = []

    def outcome(env):
        new = env.get("version", "1.0") >= "1.2"
        return env.get("dependency"), new

    def profile(env, files, calls):
        checked.append(env.get("dependency"))
        return {c["id"]: {"output": 2 if outcome(env) == ("quiet", True) else 1, "exception": None} for c in calls}

    monkeypatch.setattr(scanner, "releases", lambda name, python: ["9.0"] if name == "newest" else ["1.0", "1.1", "1.2"])
    monkeypatch.setattr(scanner.sandbox, "installed", lambda env: {n: {"version": "9.0" if n == "newest" else "1.0", "modules": [n]} for n in ("quiet", "loud", "fine", "unused", "newest")})
    monkeypatch.setattr(scanner.sandbox, "profile", profile)
    monkeypatch.setattr(scanner, "advisories", lambda name, version: found.known.get(name, []))
    monkeypatch.setattr(scanner.sandbox, "reach", lambda env, files, calls: {c["id"]: ["quiet", "loud", "fine"] for c in calls})
    monkeypatch.setattr(scanner.sandbox, "run_tests", lambda env, files: {"passed": 1 if outcome(env) == ("loud", True) else 3})
    found = Scanner(tmp_path / "t.db", tmp_path)
    found.checked, found.known = checked, {}
    return found


def test_upgrades_are_classified_without_a_model(scan):
    scan.scan("shop")
    found = {u["dependency"]: (u["outcome"], u["last_same"], u["first_different"]) for u in scan.results("shop")}
    assert found == {"quiet": (SILENT, "1.1", "1.2"), "loud": (BREAKS, "1.1", "1.2"), "fine": (SAFE, "", ""), "unused": (TESTS_ONLY, "", "")}


def test_a_later_scan_checks_only_new_releases(scan):
    scan.scan("shop")
    scan.checked.clear()
    scan.scan("shop")
    assert set(scan.checked) == {None}  # only the current environment was recorded again


def test_watched_projects_become_due(scan):
    assert scan.due(1e12) == []
    scan.set_watch("shop", 60)
    assert scan.due(1e12) == ["shop"]
    scan.scan("shop")
    assert scan.due(0) == [] and scan.watch("shop")["status"] == ""


def test_upgrades_that_only_work_together_are_found(scan, monkeypatch):
    """`loud` breaks on its own but not once `fine` is upgraded too."""
    monkeypatch.setattr(scanner.sandbox, "run_tests", lambda env, files: {
        "passed": 1 if env.get("dependency") == "loud" and env["version"] >= "1.2" and "fine==1.2" not in env["extra"] else 3})
    scan.scan("shop")
    assert {u["dependency"]: u["together"] for u in scan.results("shop")} == {"quiet": {}, "loud": {"fine": "1.2"}, "fine": {}, "unused": {}}


def test_packages_that_only_tests_need_can_be_the_missing_companion(scan, tmp_path, monkeypatch):
    (tmp_path / "shop" / "fixture.json").write_text(json.dumps({"name": "shop", "environment": {"requirements": ["test_helper[x]>=1", "loud"]}}))
    before = scanner.sandbox.installed({})
    monkeypatch.setattr(scanner.sandbox, "installed", lambda env: {**before, "test-helper": {"version": "1.0", "modules": []}})
    monkeypatch.setattr(scanner.sandbox, "run_tests", lambda env, files: {
        "passed": 1 if env.get("dependency") == "loud" and env["version"] >= "1.2" and "test-helper==1.2" not in env["extra"] else 3})
    scan.scan("shop")
    assert next(u for u in scan.results("shop") if u["dependency"] == "loud")["together"] == {"test-helper": "1.2"}


def test_vulnerabilities_are_combined_with_what_an_upgrade_changes(scan):
    scan.known = {name: [{"id": "CVE-1", "severity": "", "fixed": fixed}] for name, fixed in {"quiet": "1.1", "loud": "1.2", "fine": "1.1", "newest": ""}.items()}
    scan.scan("shop")
    assert {u["dependency"]: u["advice"] for u in scan.results("shop")} == {"quiet": "partial", "loud": "migrate", "fine": "safe", "unused": ""}
    assert "newest" in scan.vulnerable("shop")  # without a newer release there is nothing to upgrade to, but the reviewer must know
    scan.known = {}
    scan.scan("shop")
    assert scan.vulnerable("shop") == {}


def test_one_vulnerability_with_several_names_is_counted_once():
    def entry(name, aliases, fixed):
        return {"id": name, "aliases": aliases, "affected": [{"package": {"name": "X"}, "ranges": [{"type": "ECOSYSTEM", "events": [
            {"introduced": "0"}, {"fixed": "1.0"}, {"introduced": "2.0"}, {"fixed": fixed}]}]}]}
    found = summarize({"vulns": [entry("PYSEC-1", ["CVE-1"], "2.4"), entry("GHSA-1", ["CVE-1", "PYSEC-1"], "2.4"), entry("GHSA-2", [], "2.10")]}, "x", "2.1")
    assert [(a["id"], a["source"], a["fixed"]) for a in found] == [("CVE-1", "GHSA-1", "2.4"), ("GHSA-2", "GHSA-2", "2.10")]
    assert secure_version(found) == "2.10" and secure_version([*found, {"fixed": ""}]) == ""


def test_scheduled_scans_alert_only_about_something_new(scan, monkeypatch):
    sent = []
    monkeypatch.setattr("app.activity.send_alert", lambda text: sent.append(text) or True)
    scan.scan("shop", scheduled=True)
    scan.scan("shop", scheduled=True)
    scan.known = {"fine": [{"id": "CVE-1", "severity": "high", "fixed": "1.1"}]}
    scan.scan("shop", scheduled=True)
    assert len(sent) == 2 and "loud 1.2 breaks tests" in sent[0] and "CVE-1" in sent[1] and "loud" not in sent[1]


def test_a_failed_scan_does_not_stop_the_schedule(scan, monkeypatch):
    scan.set_watch("shop", 60)
    working = scanner.sandbox.installed
    monkeypatch.setattr(scanner.sandbox, "installed", lambda env: 1 / 0)
    scan.scan("shop", scheduled=True)
    assert scan.watch("shop")["status"].startswith("failed") and scan.due(1e12) == ["shop"]
    monkeypatch.setattr(scanner.sandbox, "installed", working)
    scan.scan("shop", scheduled=True)
    assert scan.watch("shop")["status"] == "" and [e["failed"] for e in scan.activity.recent()] == [0, 1]


def test_only_requirements_get_a_new_limit():
    text = '[project]\ndependencies = [\n    "sqlparse",\n]\n[project.optional-dependencies]\nsql = ["sqlparse"]\n[[tool.mypy.overrides]]\nmodule = ["sqlparse"]\n'
    spec = {"from_scan": True, "dependency": "sqlparse", "to_version": "2"}
    new = apply({"pyproject.toml": text}, spec)["pyproject.toml"]
    assert new.count('"sqlparse>=2"') == 2 and new.endswith('module = ["sqlparse"]\n')
