"""The command line check reads revisions of a real Git repository. Only the sandbox is replaced."""
import subprocess

import pytest

from app import check, upgrade_prs


@pytest.fixture
def repository(tmp_path, monkeypatch):
    def git(*args):
        subprocess.run(["git", "-C", tmp_path, "-c", "user.name=t", "-c", "user.email=t@t", *args], check=True, capture_output=True)

    def commit(version, code="def f(): return 1\n"):
        for path, text in {"requirements.txt": f"numpy=={version}\n", "shop/__init__.py": code, "tests/test_a.py": "def test(): pass\n"}.items():
            (tmp_path / path).parent.mkdir(exist_ok=True)
            (tmp_path / path).write_text(text)
        git("add", ".")
        git("commit", "-qm", version)

    class Original:
        passing, baseline, packages = 3, {"a": 1}, {"numpy": {"version": "1.0"}}

        def __init__(self, spec, files, calls):
            seen.append(files["shop/__init__.py"])

        def check(self, name, version, others):
            return "breaks tests", 1, []

    seen = []
    git("init", "-q")
    commit("1.0")
    git("branch", "target")
    commit("2.0", "raise SystemExit  # from the pull request\n")
    monkeypatch.setattr(upgrade_prs, "Original", Original)
    monkeypatch.setattr(upgrade_prs, "releases", lambda name, python: ["1.0", "2.0"])
    monkeypatch.setattr(upgrade_prs, "advisories", lambda name, version: [])
    return tmp_path, seen


def run(monkeypatch, *args):
    monkeypatch.setattr("sys.argv", ["check", *map(str, args)])
    return check.main()


def test_versions_come_from_the_pull_request_but_code_from_its_target(repository, monkeypatch, capsys, tmp_path_factory):
    folder, ran = repository
    summary = tmp_path_factory.mktemp("job") / "summary.md"
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(summary))
    assert run(monkeypatch, folder, "--base", "target") == 1
    assert "numpy 1.0 to 2.0" in capsys.readouterr().out and "tests break" in summary.read_text()
    assert ran == ["def f(): return 1\n"]


def test_other_pull_requests_pass(repository, monkeypatch, capsys):
    assert run(monkeypatch, repository[0], "--base", "HEAD") == 0
    assert "nothing to check" in capsys.readouterr().out


@pytest.mark.parametrize("args", [("--base", "missing"), ("--base", "--output=x"), ("--to", "other==1"), ("--to", "numpy==1;x")])
def test_wrong_input_is_reported_and_never_a_success(repository, monkeypatch, args):
    folder, ran = repository
    assert run(monkeypatch, folder, f"{args[0]}={args[1]}") == 2 and not ran


def test_a_project_it_cannot_read_passes_when_nothing_is_upgraded(repository, monkeypatch):
    folder = repository[0]

    def git(*args):
        subprocess.run(["git", "-C", folder, "-c", "user.name=t", "-c", "user.email=t@t", *args], check=True, capture_output=True)

    git("checkout", "-q", "target")
    git("rm", "-rq", "tests")
    git("commit", "-qm", "no tests")
    (folder / "requirements.txt").write_text("numpy==2.0\n")
    git("commit", "-qam", "upgrade")
    assert run(monkeypatch, folder, "--base", "HEAD") == 0
    assert run(monkeypatch, folder, "--base", "HEAD~1") == 2  # an upgrade it cannot check
