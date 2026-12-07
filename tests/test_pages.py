"""Every page opens, and nothing works without signing in."""
import json

import pytest
from fastapi.testclient import TestClient


@pytest.fixture
def web(tmp_path, monkeypatch):
    monkeypatch.setenv("TRACELOCK_REVIEWER_PASSWORD", "a-test-password")
    monkeypatch.setenv("GITHUB_TOKEN", "")
    from app import main
    from app.service import Service
    from app.db import connect
    monkeypatch.setattr(main, "PASSWORD", "a-test-password")
    monkeypatch.setattr(main, "service", Service(tmp_path))
    run = tmp_path / "runs" / "r1"
    run.mkdir()
    (run / "patch.json").write_text(json.dumps({"base_revision": "x", "diff": "--- a/a.py\n+++ b/a.py\n@@ -1 +1 @@\n-a\n+b\n", "files": {"a.py": "b"}, "tests": []}))
    check = {"event": "verify", "attempt": 0, "tests_passed": True, "passed": False, "warnings": [], "drift": [
        {"case": "a", "kind": "value_mismatch", "path": "output.total", "before": 1, "after": 2, "signature": "value_mismatch"}]}
    refused = [{"event": "policy_rejected", "time": 5, "attempt": 1, "reason": "shop/a.py: patch may not reach the system through other objects: ['os']"},
               {"event": "policy_rejected", "time": 6, "attempt": 2, "reason": "shop/a.py: text to replace not found: 'x'"},
               {"event": "tool_call", "time": 7, "tool": "read_file", "args": {"path": "/run/secrets/key"}, "allowed": False, "reason": "/run/secrets/key: outside the repository workspace"}]
    (run / "trace.jsonl").write_text("\n".join(map(json.dumps, [{"event": "baseline", "observations": {"a": 1}, "not_observed": []}, check, *refused])))
    with connect(tmp_path / "tracelock.db") as db:
        db.execute("INSERT INTO runs VALUES ('r1', 'pydantic_01_orders', 'applied', '', 0)")
    repo = tmp_path / "projects" / "me-shop-aaaaaaa"
    (repo / "repo").mkdir(parents=True)
    (repo / "fixture.json").write_text(json.dumps({"name": repo.name, "source": "https://github.com/me/shop/tree/" + "a" * 40}))
    (repo / "corpus.json").write_text("[]")
    changes = [{"text": "A value changes", "field": "total", "differences": ["d"], "example": {"case": "a", "before": 1, "after": 2}}]
    main.service.pulls._save("me/shop", 7, {"head": "h", "base": "b", "upgrades": {"numpy": ("1.0", "2.0")}, "outcome": "changes behavior silently",
        "detail": repo.name, "changes": changes, "tests_before": 3, "tests_after": 3, "inputs": 9, "different": 1, "fixes": ["CVE-1"]}, 0)
    main.service.scanner.store(repo.name, "numpy", "numpy", "1.0", "2.0", "changes behavior silently", 3, 3, [], "1.4", "1.5")
    with connect(tmp_path / "tracelock.db") as db:
        db.execute("INSERT INTO advisories VALUES (?,?,?,?)", (repo.name, "numpy", "1.0", json.dumps(
            [{"id": "CVE-1", "source": "GHSA-1", "summary": "s", "severity": "high", "fixed": "1.6"}])))
    main.service.plans._save({"project": repo.name, "steps": [{"packages": {"numpy": "2.0"}, "agent": True, "why": "Breaks tests", "run_id": "r1"}],
                              "left_out": {"x": "conflicts with the other upgrades"}, "pull_request": "", "created_at": 0})
    main.service.costs.record({"model": "m", "input_tokens": 1000, "output_tokens": 10})
    main.service.activity.note("Dependency scan", repo.name, "nothing new", scheduled=True, seconds=3)
    return TestClient(main.app, base_url="https://testserver")


PAGES = ["/", "/activity", "/memory", "/costs", "/security", "/runs/r1", "/runs/r1/patch", "/runs/r1/trace", "/projects/pydantic_01_orders", "/projects/me-shop-aaaaaaa", "/recorder.py"]


def test_every_page_opens_after_signing_in(web):
    for page in PAGES:
        assert web.get(page).url.path == "/login"
    web.post("/login", data={"password": "a-test-password"})
    for page in PAGES:
        answer = web.get(page)
        assert answer.status_code == 200 and answer.url.path == page, page


def test_actions_need_a_session_and_a_valid_request(web):
    assert web.post("/runs/r1/pull-request").url.path == "/login"
    web.post("/login", data={"password": "a-test-password"})
    assert web.post("/runs/r1/pull-request").status_code == 409  # not imported from GitHub, no token
    assert web.post("/runs/r1/undo").status_code == 409  # approved before this was recorded
    assert web.post("/runs", data={"project": "nothing"}).status_code == 409
    assert web.post("/projects/nothing/scan").status_code == 409
    assert web.post("/projects/nothing/plan").status_code == web.post("/projects/nothing/plan/next").status_code == 409
    assert web.post("/projects/nothing/written-calls").status_code == 409
    assert web.post("/projects/pydantic_01_orders/pulls").status_code == 409  # not imported from GitHub
    assert web.post("/projects/me-shop-aaaaaaa/pulls/7/comment").status_code == 409  # no token


def test_the_security_page_shows_what_guardrails_refused(web):
    web.post("/login", data={"password": "wrong-password-1"})
    web.post("/login", data={"password": "a-test-password"})
    page = web.get("/security").text
    assert "Code a patch may not add" in page and "Reads stay in the repository" in page and "sign-in with a wrong password" in page
    assert "text to replace not found" not in page  # an ordinary mistake, not a guardrail
    assert "wrong password" not in web.get("/activity").text
