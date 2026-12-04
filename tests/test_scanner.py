import json

import pytest

from app import scanner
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
    monkeypatch.setattr(scanner.sandbox, "reach", lambda env, files, calls: {"quiet": 1, "loud": 1, "fine": 1})
    monkeypatch.setattr(scanner.sandbox, "run_tests", lambda env, files: {"passed": 1 if outcome(env) == ("loud", True) else 3})
    found = Scanner(tmp_path / "t.db", tmp_path)
    found.checked = checked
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
