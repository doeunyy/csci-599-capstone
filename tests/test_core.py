import pytest

from app.execution.fingerprint import compare, error_detail_changes
from app.execution.coverage import synthesize, uncovered
from app.execution.variants import expand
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
    assert error_detail_changes(failing("value_error.str.regex"), failing("string_pattern_mismatch"))[0]["count"] == 1
    assert error_detail_changes(failing("same"), failing("same")) == []
