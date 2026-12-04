import json

import httpx
import pytest

from app.github import PullRequestRefused, open_pull_request, report

SOURCE = "https://github.com/me/shop/tree/" + "a" * 40
PATCH = {"files": {"run.py": "new"}}


def github(requests, push=True):
    def answer(request):
        requests.append((request.method, request.url.path, json.loads(request.content or "null")))
        path = request.url.path.removeprefix("/repos/me/shop")
        return httpx.Response(200, json={
            "": {"permissions": {"push": push}, "default_branch": "main"}, f"/git/commits/{'a' * 40}": {"tree": {"sha": "t0"}},
            "/git/trees/t0": {"tree": [{"path": "run.py", "mode": "100755", "type": "blob"}]}, "/git/trees": {"sha": "t1"},
            "/git/commits": {"sha": "c1"}, "/git/refs": {}, "/pulls": {"html_url": "https://github.com/me/shop/pull/1"}}[path])
    return httpx.Client(base_url="https://api.github.com", transport=httpx.MockTransport(answer))


def test_a_pull_request_contains_exactly_the_approved_files():
    requests = []
    assert open_pull_request("t", SOURCE, PATCH, "b", "title", "body", github(requests)).endswith("/pull/1")
    sent = {path: data for method, path, data in requests if method == "POST"}
    assert sent["/repos/me/shop/git/trees"]["tree"] == [{"path": "run.py", "mode": "100755", "type": "blob", "content": "new"}]
    assert sent["/repos/me/shop/git/commits"]["parents"] == ["a" * 40]


@pytest.mark.parametrize("token, source, push", [("", SOURCE, True), ("t", "https://evil.example/me/shop/tree/" + "a" * 40, True), ("t", SOURCE, False)])
def test_nothing_is_written_without_token_source_and_permission(token, source, push):
    requests = []
    with pytest.raises(PullRequestRefused):
        open_pull_request(token, source, PATCH, "b", "title", "body", github(requests, push))
    assert not [r for r in requests if r[0] == "POST"]


def test_the_report_shows_what_the_upgrade_alone_would_change():
    drift = [{"case": "a", "signature": "type_mismatch:int->str"}]
    check = {"event": "verify", "warnings": []}
    text = report({"dependency": "x", "from_version": "1", "to_version": "2"}, [
        {"event": "baseline", "observations": {"a": 1, "b": 2}, "not_observed": ["m:f @someone `x`"]},
        {**check, "tests_passed": True, "drift": drift}, {**check, "tests_passed": True, "drift": []}], [])
    assert "of 2 compared | 1 | 0 |" in text and "Type changes: int to str" in text and "@" not in text
