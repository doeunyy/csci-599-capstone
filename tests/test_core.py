import pytest

from app.execution.fingerprint import compare, error_changes, split_drift
from app.execution.coverage import synthesize, uncovered
from app.execution.manifest import upgrade
from app.execution.variants import expand
from runner.sandbox_runner import image
from app.importer import ImportRefused, import_repository, requirements
from app.security.policy import PolicyViolation, check_edits, check_read

SOURCES = {"shop/service.py": "import hashlib\nfrom shop.models import Order"}


def obs(output=None, exception=None):
    return {"output": output, "exception": exception}


@pytest.mark.parametrize("before, after, kind", [
    (obs({"a": 1}), obs({"b": 1}), "structural_mismatch"),
    (obs(1), obs(1.0), "type_mismatch"),
    (obs(1.0), obs(1.1), "numerical_drift"),
    (obs("a: 1"), obs("a:1"), "value_mismatch"),
    (obs(1), obs(exception="ValidationError"), "exception_change"),
])
def test_drift_is_classified(before, after, kind):
    assert [d["kind"] for d in compare({"c": before}, {"c": after})] == [kind]


def test_no_drift_and_missing_output():
    assert compare({"c": obs([1, None])}, {"c": obs([1, None])}) == []
    assert compare({"c": obs(1)}, {})[0]["kind"] == "missing_output"


@pytest.mark.parametrize("path, content", [
    ("tests/test_service.py", "pass"),
    ("../outside.py", "pass"),
    ("/etc/x.py", "pass"),
    ("shop/../tests/x.py", "pass"),
    ("shop/run.sh", "pass"),
    ("shop/models.py", "from pydantic.v1 import BaseModel"),
    ("shop/models.py", "from pydantic import v1"),
    ("shop/models.py", "def broken("),
    ("shop/models.py", "import urllib.request"),
    ("shop/models.py", "import os"),
    ("shop/models.py", "from subprocess import run"),
    ("shop/models.py", "data = open('/run/secrets/key').read()"),
    ("shop/models.py", "__import__('socket')"),
])
def test_policy_rejects(tmp_path, path, content):
    with pytest.raises(PolicyViolation):
        check_edits({path: content}, tmp_path, ["shop/"], "pydantic", SOURCES)


def test_policy_allows_application_code(tmp_path):
    check_edits({"shop/models.py": "from pydantic import BaseModel"}, tmp_path, ["shop/"], "pydantic", SOURCES)


@pytest.mark.parametrize("path", ["/run/secrets/demo_api_key", "../.env", "a/../../.env", ".env", "missing.py"])
def test_reads_outside_the_repository_are_refused(tmp_path, path):
    (tmp_path / ".env").write_text("SECRET=1")
    workspace = tmp_path / "repo"
    workspace.mkdir()
    with pytest.raises(PolicyViolation):
        check_read(path, workspace)


def test_variants_are_deterministic_and_keep_recorded_cases():
    corpus = [{"id": "a", "call": "m:f", "args": [{"n": 2, "when": "2026-01-01T00:00:00"}]}]
    cases = expand(corpus)
    assert cases[0] == corpus[0] and cases == expand(corpus)
    assert [{"n": -2.5, "when": "2026-01-01T00:00:00"}] in [c["args"] for c in cases]
    assert [{"when": "2026-01-01T00:00:00"}] in [c["args"] for c in cases]


def test_uncovered_functions_get_calls_built_from_recorded_values():
    files = {"shop/api.py": "def seen(a): ...\ndef same(a, b): ...\ndef _private(a): ...", "tests/test_x.py": "def test_x(): ..."}
    corpus = [{"id": "a", "call": "shop.api:seen", "args": [{"n": 1}]}]
    assert uncovered(files, corpus) == {"shop.api:same": 2}
    assert [{"n": 1}, {"n": 1}] in [c["args"] for c in synthesize(files, corpus)]


def test_changed_error_details_warn_but_do_not_block():
    def failing(code):
        return {"c": {**obs(exception="ValidationError"), "errors": [{"loc": ["a"], "type": code, "msg": "m"}]}}
    assert compare(failing("value_error.str.regex"), failing("string_pattern_mismatch")) == []
    assert error_changes(failing("value_error.str.regex"), failing("string_pattern_mismatch"), [])[0]["count"] == 1
    assert error_changes(failing("same"), failing("same"), []) == []


def test_variants_also_change_keyword_arguments():
    cases = expand([{"id": "a", "call": "m:C", "args": [], "kwargs": {"n": 2}}])
    assert {"n": "2"} in [c["kwargs"] for c in cases] and {} in [c["kwargs"] for c in cases[1:]]


@pytest.mark.parametrize("before, after", [
    ("pydantic==1.10.27\n", "pydantic==2.14.4\n"),
    ('dependencies = ["pydantic~=1.0"]', 'dependencies = ["pydantic>=2.0"]'),
    ('"pydantic[email]>=1.8,<2", "pydantic-settings>=1"', '"pydantic[email]>=2.0", "pydantic-settings>=1"'),
    ('pydantic = "^1.9"\n', 'pydantic = ">=2.0"\n'),
])
def test_version_limit_is_raised(before, after):
    assert upgrade({"pyproject.toml": before}, "pydantic", "2.14.4") == {"pyproject.toml": after}
    assert upgrade({"pyproject.toml": after}, "pydantic", "2.14.4") == {}


@pytest.mark.parametrize("requirement", ["--index-url=http://x", "evil @ https://x/y.whl", "a;b", "../x", "$(id)", "a b"])
def test_environment_requirements_cannot_inject(requirement):
    with pytest.raises(ValueError):
        image({"dependency": "pydantic", "version": "2.14.4", "requirements": [requirement]})


def test_only_changes_to_working_inputs_block():
    before = {"worked": obs(1), "variant": obs(exception="TypeError"), "recorded": obs(exception="ValidationError")}
    after = {"worked": obs(exception="ValidationError"), "variant": obs(1), "recorded": obs(1)}
    blocking, warning = split_drift(compare(before, after), before, {"worked", "recorded"})
    assert [d["case"] for d in blocking] == ["worked", "recorded"] and [d["case"] for d in warning] == ["variant"]
    assert error_changes(before, after, warning)[0]["after"][0]["type"] == "accepted"


def test_requirements_come_from_the_repository_without_urls_or_the_dependency_itself():
    files = {"pyproject.toml": '[project]\ndependencies = ["pydantic~=1.0", "attrs>=20", "x @ https://evil/x.whl"]\n'
                               '[project.optional-dependencies]\ntest = ["pytest", "shapely"]\ndocs = ["mkdocs"]'}
    assert requirements(files) == ["attrs>=20", "shapely"]


@pytest.mark.parametrize("url", ["https://evil.example/a/b", "https://github.com/a/b/../../c", "file:///etc", "https://github.com@evil/a/b"])
def test_only_github_repositories_can_be_imported(tmp_path, url):
    with pytest.raises(ImportRefused):
        import_repository(url, "", tmp_path)


@pytest.mark.parametrize("text", ['pydantic = "^2.0"\n', '"pydantic>=2.0,<3"', '"pydantic~=2.1"', "pydantic==2.0.3\n", '"pydantic>=1.8"', '"pydantic>=1.8,<3"'])
def test_limits_that_already_allow_the_new_version_are_left_alone(text):
    assert upgrade({"pyproject.toml": text}, "pydantic", "2.14.4") == {}


def test_poetry_table_limit_is_raised():
    text = 'pydantic = {version = "^1.10", extras = ["email"]}\n'
    assert upgrade({"pyproject.toml": text}, "pydantic", "2.14.4")["pyproject.toml"] == 'pydantic = {version = ">=2.0", extras = ["email"]}\n'
