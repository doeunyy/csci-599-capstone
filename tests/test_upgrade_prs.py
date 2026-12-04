"""Pull requests that raise versions are checked without running anything they contain."""
import json

import pytest

from app import upgrade_prs
from app.scanner import SAFE, SILENT, UNKNOWN, Scanner
from app.upgrade_prs import NotAnUpgrade, PullRequests, comment_text, version_changes

LOCK = '[[package]]\nname = "{}"\nversion = "{}"\n'


@pytest.fixture(autouse=True)
def index(monkeypatch):
    monkeypatch.setattr(upgrade_prs, "releases", lambda name, python: ["1.0", "1.5", "2.0", "3.0"])


@pytest.mark.parametrize("before, after, expected", [
    ("numpy==1.0\n", "numpy==2.0\n", {"numpy": ("1.0", "2.0")}),
    ("numpy>=1,<2\nhttpx\n", "numpy>=1,<3\nhttpx\n", {"numpy": ("", "2.0")}),
])
def test_the_new_version_is_read_from_the_limits(before, after, expected):
    assert version_changes({"requirements.txt": before}, {"requirements.txt": after}, "3.12") == expected


def test_a_lock_file_decides_the_version():
    def files(version):
        return {"pyproject.toml": '[project]\ndependencies = ["Num_Py>=1"]', "uv.lock": LOCK.format("num-py", version) + LOCK.format("other", version)}
    assert version_changes(files("1.0"), files("1.5"), "3.12") == {"num-py": ("1.0", "1.5")}


@pytest.mark.parametrize("after", ["numpy==1.0\nnumpyy==1.0\n", "numpy==1.0  # nothing new\n"])
def test_new_packages_and_empty_changes_are_not_upgrades(after):
    with pytest.raises(NotAnUpgrade):
        version_changes({"requirements.txt": "numpy==1.0\n"}, {"requirements.txt": after}, "3.12")


class GitHub:
    """Two pull requests: number 1 raises a version, number 2 changes code."""
    name, sent, head = "me/shop", [], "h1"

    def __init__(self, *_):
        pass

    def call(self, method, path, **data):
        if method != "GET":
            GitHub.sent.append((method, path, data["body"]))
            return {"id": 55}
        if "/files" in path:
            return [{"filename": "requirements.txt"}] if "/1/" in path else [{"filename": "requirements.txt"}, {"filename": "shop/a.py"}]
        return [{"number": n, "head": {"sha": GitHub.head}, "base": {"sha": "b"}} for n in (1, 2)]

    def text(self, path, revision):
        return "numpy==1.0\n" if revision == "b" else "numpy==2.0\n"


@pytest.fixture
def pulls(tmp_path, monkeypatch):
    class Original:
        passing, baseline, packages = 3, {"a": 1, "b": 2}, {"numpy": {"version": "1.0", "modules": ["numpy"]}}

        def __init__(self, spec, files, calls):
            assert files == {"requirements.txt": "numpy==1.0\n", "shop/a.py": ""} and spec["environment"]["extra"] == ["numpy==1.0"]

        def check(self, name, version, others):
            assert (name, version, others) == ("numpy", "2.0", {})
            return SILENT, 3, [{"case": "a", "kind": "value_mismatch", "path": "output.total", "before": "@everyone `x`", "after": 2, "signature": "value_mismatch"}]

    GitHub.sent, GitHub.head = [], "h1"
    monkeypatch.setattr(upgrade_prs, "advisories", lambda name, version: [{"id": "CVE-1", "fixed": "1.5"}, {"id": "CVE-2", "fixed": "3.0"}])
    monkeypatch.setattr(upgrade_prs, "Repository", GitHub)
    monkeypatch.setattr(upgrade_prs, "Original", Original)
    monkeypatch.setattr(upgrade_prs, "fetch", lambda url, ref: (
        {"name": "me-shop-b", "environment": {"python": "3.12"}}, {"requirements.txt": "numpy==1.0\n", "shop/a.py": ""}))
    (tmp_path / "shop").mkdir()
    (tmp_path / "shop" / "corpus.json").write_text("[]")
    return PullRequests(tmp_path / "t.db", tmp_path, Scanner(tmp_path / "t.db", tmp_path), "token")


def test_only_version_changes_are_checked_and_a_fix_can_start_from_them(pulls):
    pulls.check_all("me/shop", "shop")
    assert pulls.watch("me/shop")["status"] == ""
    (found,) = pulls.results("me/shop")
    assert (found["number"], found["outcome"], found["different"], found["inputs"]) == (1, SILENT, 1, 2)
    assert GitHub.sent == []  # comments only when the reviewer asked for them
    assert pulls.scanner.results("me-shop-b")[0]["to_version"] == "2.0" and json.loads((pulls.projects / "me-shop-b" / "corpus.json").read_text()) == []


def test_a_pull_request_gets_one_comment_that_is_updated(pulls):
    pulls.check_all("me/shop", "shop", comment=True)
    pulls.check_all("me/shop", "shop", comment=True)  # nothing new
    GitHub.head = "h2"
    pulls.check_all("me/shop", "shop", comment=True)
    assert [(m, p) for m, p, _ in GitHub.sent] == [("POST", "/issues/1/comments"), ("PATCH", "/issues/comments/55")]
    assert "CVE-1" in GitHub.sent[0][2] and "CVE-2" not in GitHub.sent[0][2]  # the second one is fixed only in a later release
    assert "although all tests pass" in GitHub.sent[0][2] and "@" not in GitHub.sent[0][2] and "`" not in GitHub.sent[0][2]


def test_comments_explain_why_something_was_not_checked():
    text = comment_text({"upgrades": {}, "outcome": UNKNOWN, "detail": "it adds or removes a package", "changes": [], "fixes": []})
    assert "adds or removes a package" in text and "|" not in text and SAFE not in text
