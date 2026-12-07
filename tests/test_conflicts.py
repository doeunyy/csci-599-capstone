import pytest

from app.execution import conflicts
from app.execution.manifest import apply


@pytest.fixture
def search(monkeypatch):
    """Package `b` has releases 1 to 9 and the upgrade installs release 8. `fits` says with which ones the tests pass."""
    tried = []

    def find(fits, newest=9, fixed=("a",), hint=""):
        def run_tests(env, files):
            pins = dict(p.split("==") for p in env["extra"])
            tried.append(pins)
            return {"passed": 5 if fits(int(pins.get("b", 8))) else 1}

        monkeypatch.setattr(conflicts.sandbox, "installed", lambda env: {"a": {"version": "2"}, "same": {"version": "1"}} | (
            {"b": {"version": "8"}, "c": {"version": "1"}} if env["extra"] == ["a==2"] else {}))
        monkeypatch.setattr(conflicts.sandbox, "run_tests", run_tests)
        monkeypatch.setattr(conflicts, "releases", lambda name, python: [str(i) for i in range(1, newest + 1)])
        return conflicts.find({"extra": []}, {"extra": ["a==2"]}, {}, set(fixed), 5, hint)

    find.tried = tried
    return find


def test_a_release_that_was_repaired_is_excluded(search):
    assert search(lambda v: v != 8) == {"b": ("9", "!=8")}


def test_the_newest_older_release_that_fits_is_found(search):
    assert search(lambda v: v <= 5, newest=8) == {"b": ("5", "<6")}


def test_nothing_is_pinned_when_no_release_helps(search):
    assert search(lambda v: False) == {} and len(search.tried) <= conflicts.MAX_TRIALS


def test_the_package_the_agent_named_comes_first(search):
    search(lambda v: v != 8, hint="c is broken")
    assert "c" in search.tried[1]


LIMIT = {"from_scan": True, "dependency": "big-lib", "to_version": "2", "limits": {"small": "!=1.4"}}


@pytest.mark.parametrize("path, before, after", [
    ("requirements.txt", "big-lib[x]==1\nz\n", "big-lib[x]==2\nsmall!=1.4\nz\n"),
    ("pyproject.toml", '[project]\ndependencies = [\n  "big_lib >=1",\n]\n', '[project]\ndependencies = [\n  "big_lib>=2",\n  "small!=1.4",\n]\n'),
    ("pyproject.toml", '[tool.poetry.dependencies]\nbig-lib = {version = "^1"}\n', '[tool.poetry.dependencies]\nbig-lib = {version = ">=2"}\nsmall = "!=1.4"\n'),
    ("setup.py", "setup(install_requires=['big-lib>=1', 'z'])", "setup(install_requires=['big-lib>=2', 'small!=1.4', 'z'])"),
    ("requirements.txt", "big-lib==1\nsmall\n", "big-lib==2\nsmall\n"),
])
def test_the_limit_is_written_next_to_the_upgraded_package(path, before, after):
    assert apply({path: before}, LIMIT) == {path: after}
