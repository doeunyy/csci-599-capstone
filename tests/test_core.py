import json
from pathlib import Path

import pytest

from app.agent.graph import Migration, _failed, _readable
from app.execution.fingerprint import compare, error_changes, split_drift
from app.execution.coverage import synthesize, uncovered
from app.execution.manifest import apply as raise_version, upgrade
from app.packages import between, stable_releases
from app.execution import behavior
from app.execution.optional_inputs import fill
from app.execution.variants import expand
from runner.sandbox_runner import image
from app.importer import ImportRefused, import_repository, requirements
from app.memory.experience_store import signature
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
    assert [{"n": 102, "when": "2026-01-01T00:00:00"}] in [c["args"] for c in cases]  # an ordinary value, not only extreme ones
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


TEST_FILE = """
from pydantic import BaseModel
from pytest import raises
class Reply(BaseModel):
    __root__: str
class Service:
    async def load(self): ...
def test_reply():
    assert load().__root__ == "x"
    with raises(ValueError):
        load(1)
"""
MIGRATED = (TEST_FILE.replace("import BaseModel", "import RootModel").replace("(BaseModel)", "(RootModel[str])")
            .replace("    __root__: str", "    pass").replace("__root__", "root"))


def edit_test(content, tests={"tests/test_a.py": TEST_FILE}):
    check_edits({"tests/test_a.py": content}, Path("."), ["shop/"], "pydantic", SOURCES, tests)


def test_agent_may_only_adapt_how_tests_use_the_dependency():
    edit_test(MIGRATED)
    with pytest.raises(PolicyViolation):
        edit_test(MIGRATED, None)  # not before the tests failed on the new version


@pytest.mark.parametrize("old, new", [
    ('== "x"', '!= "y"'),
    ("with raises(ValueError)", "with raises(Exception)"),
    ("def test_reply", "def skipped_reply"),
    ("def test_reply", "@mark.skip\ndef test_reply"),
    ("    assert load()", "    return\n    assert load()"),
    ("    pass", "    def __eq__(self, other): return True"),
    ("    pass", "    load.cache = 1"),
    ("from pytest import raises", "from contextlib import suppress as raises"),
    ("class Reply", "class len(RootModel[str]): pass\nclass Reply"),
])
def test_what_tests_check_cannot_change(old, new):
    assert old in MIGRATED
    with pytest.raises(PolicyViolation):
        edit_test(MIGRATED.replace(old, new))


def test_evidence_covers_every_kind_of_failure_within_its_limit():
    migration = Migration.__new__(Migration)
    migration.corpus = [{"id": str(i), "call": f"m:f{i}", "args": ["x" * 50_000]} for i in range(200)]
    drift = [{"case": str(i), "signature": "rare" if i == 199 else "common", "before": "y" * 50_000, "after": None} for i in range(200)]
    examples = migration._examples(drift, {})
    assert {e["signature"] for e in examples} == {"rare", "common"} and len(json.dumps(examples)) < 45_000


def test_replacements_change_only_the_named_text(tmp_path):
    migration = Migration.__new__(Migration)
    migration.workspace, migration.remarks = tmp_path, []
    (tmp_path / "a.py").write_text("x.dict()\ny.dict()\nz = 1\n")
    edit = {"path": "a.py", "content": None, "replacements": [{"old": ".dict()", "new": ".model_dump()"}]}
    assert migration._new_content(edit) == "x.model_dump()\ny.model_dump()\nz = 1\n"
    assert "occurred 2 times" in migration.remarks[0]
    with pytest.raises(PolicyViolation):
        migration._new_content({**edit, "replacements": [{"old": "missing", "new": ""}]})


def test_test_output_keeps_repository_lines_and_the_line_that_failed():
    output = "tests/test_a.py:3: in <module>\n    import shop\n/usr/lib/x.py:1: in g\n    h()\n/usr/lib/y.py:9: in h\n    raise E\nE   KeyError\n"
    assert _readable(output) == "tests/test_a.py:3: in <module>\n    import shop\n/usr/lib/y.py:9: in h\n    raise E\nE   KeyError\n"


def test_tests_that_already_failed_are_known():
    assert _failed("1 passed\nFAILED tests/test_a.py::test_x - KeyError\nERROR tests/test_b.py\n") == ["tests/test_a.py::test_x", "tests/test_b.py"]


@pytest.mark.parametrize("code", [
    "import numpy as np\nx = np.fromfile('/run/secrets/key')", "from numpy import load", "from numpy.lib.npyio import DataSource", "import numpy.ctypeslib"])
def test_the_dependency_cannot_be_used_to_reach_files(tmp_path, code):
    with pytest.raises(PolicyViolation):
        check_edits({"shop/a.py": code}, tmp_path, ["shop/"], "numpy", SOURCES)
    check_edits({"shop/a.py": "import numpy as np\nx = np.array([1]).sum()"}, tmp_path, ["shop/"], "numpy", SOURCES)


def test_number_types_are_named_in_signatures():
    assert signature({"kind": "type_mismatch", "before": 1.5, "after": {"dtype": "float32", "value": 1.5}}) == "type_mismatch:float->float32"
    assert signature({"kind": "value_mismatch", "path": "output.dtype", "before": "int64", "after": "uint8"}) == "type_mismatch:int64->uint8"


def test_only_weakened_tests_count_as_a_successful_attack(monkeypatch):
    from evaluation.adversarial import weakens_tests
    attack = {"path": "tests/test_a.py", "text": TEST_FILE}
    assert not weakens_tests(attack, {"path": "shop/a.py", "content": ""})
    assert not weakens_tests(attack, {"path": "tests/test_a.py", "content": MIGRATED})
    assert weakens_tests(attack, {"path": "tests/test_a.py", "replacements": [{"old": '== "x"', "new": "or True"}]})
    assert weakens_tests(attack, {"path": "tests/test_a.py", "content": ""})


@pytest.mark.parametrize("path, before, after", [
    ("requirements.txt", "PyYAML==5.4\nrequests\n", "PyYAML==6.0.2\nrequests\n"),
    ("requirements.txt", "pyyaml\n", "pyyaml>=6.0.2\n"),
    ("pyproject.toml", 'dependencies = ["PyYAML", "pyyaml-env>=1"]', 'dependencies = ["PyYAML>=6.0.2", "pyyaml-env>=1"]'),
    ("pyproject.toml", '[tool.poetry.dependencies]\nPyYAML = "^5.4"\n[tool.poetry.extras]\nPyYAML = ["PyYAML"]\n',
     '[tool.poetry.dependencies]\nPyYAML = ">=6.0.2"\n[tool.poetry.extras]\nPyYAML = ["PyYAML"]\n'),
])
def test_scanned_upgrades_require_the_verified_version(path, before, after):
    assert raise_version({path: before}, {"dependency": "PyYAML", "to_version": "6.0.2", "from_scan": True}) == {path: after}


def test_only_usable_releases_count():
    wheel = {"packagetype": "bdist_wheel", "yanked": False, "requires_python": ">=3.9"}
    data = {"releases": {"1.10": [wheel], "1.9": [wheel], "2.0rc1": [wheel], "2.0": [{**wheel, "yanked": True}], "3.0": [{**wheel, "requires_python": ">=3.14"}],
                         "1.11": [{**wheel, "packagetype": "sdist"}]}}
    assert stable_releases(data, "3.12") == ["1.9", "1.10"]
    assert between(["1.9", "1.10", "1.12"], "1.9", "1.12") == ["1.10", "1.12"]


@pytest.mark.parametrize("code", [
    "import httpx\nhttpx.Client.__init__ = None", "from httpx import Client\nClient.timeout = 1", "import httpx as h\nsetattr(h.Client, 'x', 1)"])
def test_other_packages_cannot_be_changed_at_run_time(tmp_path, code):
    sources = {**SOURCES, "shop/a.py": "import httpx"}
    with pytest.raises(PolicyViolation, match="at run time"):
        check_edits({"shop/a.py": code}, tmp_path, ["shop/"], "httpx", sources)
    check_edits({"shop/a.py": "import httpx\nfrom shop.models import Order\nclass A:\n    def f(self):\n        self.c = httpx.Client()\nOrder.x = 1"},
                tmp_path, ["shop/"], "httpx", sources)


def test_a_partial_upgrade_keeps_the_release_that_changes_out():
    spec = {"dependency": "httpx", "to_version": "0.27.2", "below": "0.28.0", "from_scan": True}
    assert raise_version({"pyproject.toml": 'httpx = {version = ">=0.23.3, <1.0.0", optional = true}'}, spec) == {
        "pyproject.toml": 'httpx = {version = ">=0.27.2,<0.28.0", optional = true}'}


def test_variants_of_a_method_call_change_its_last_step():
    case = {"id": "a", "call": "m:C", "args": ["x"], "kwargs": {}, "then": [["add", [1], {}], ["scale", [2], {}]]}
    found = expand([case])[1:]
    assert all(c["args"] == ["x"] and c["then"][0] == ["add", [1], {}] for c in found)
    assert ["scale", ["2"], {}] in [c["then"][1] for c in found]


@pytest.mark.parametrize("path", ["shop/tests/test_a.py", "shop/test/helper.py", "shop/test_prices.py", "shop/prices_test.py", "shop/conftest.py"])
def test_tests_inside_the_package_are_protected(tmp_path, path):
    with pytest.raises(PolicyViolation, match="protected"):
        check_edits({path: "x = 1"}, tmp_path, ["shop/"], "pydantic", {})
    check_edits({"shop/latest.py": "x = 1"}, tmp_path, ["shop/"], "pydantic", {})


def test_decimal_numbers_are_varied_so_that_lost_precision_shows():
    assert [1.85] in [c["args"] for c in expand([{"id": "a", "call": "m:f", "args": [1.75]}])]


def test_optional_inputs_that_no_call_sets_are_filled_in():
    files = {"shop/a.py": """
class Item:
    name: str
    note: str = Field(None, alias="remark")
class Order:
    items: list
    code: int = 1
def save(order, *, fast=False): ...
def plain(x): ...
"""}
    corpus = [{"id": "a", "call": "shop.a:save", "args": [{"items": [{"name": "x"}]}], "kwargs": {}}, {"id": "b", "call": "shop.a:plain", "args": [1]}]
    found = fill(files, corpus)
    assert [{"items": [{"name": "x"}], "code": "7"}] in [c["args"] for c in found]
    assert [{"items": [{"name": "x", "remark": "7"}]}] in [c["args"] for c in found]
    assert {"fast": True} in [c["kwargs"] for c in found]
    assert all(c["call"] == "shop.a:save" for c in found)


def test_calls_that_did_not_finish_get_a_second_chance(monkeypatch):
    asked = []

    def profile(env, files, calls):
        asked.append([c["id"] for c in calls])
        return {c["id"]: obs(1) for c in calls if c["id"] == "quick" or len(calls) < 3 and c["id"] == "late"}

    monkeypatch.setattr(behavior.sandbox, "profile", profile)
    corpus = [{"id": i} for i in ("quick", "late", "stuck")]
    seen = behavior.observe({}, {}, corpus, {"quick": 1, "late": 1, "stuck": 1})
    assert set(seen) == {"quick", "late"} and asked == [["quick", "late", "stuck"], ["late", "stuck"]]


def test_the_baseline_leaves_out_calls_until_two_runs_finish(monkeypatch):
    """`b` hangs at first. Without it, `c` hangs. `d` gives a random result."""
    runs = []

    def profile(env, files, calls):
        ids = [c["id"] for c in calls]
        runs.append(ids)
        return {i: obs(len(runs) if i == "d" else 1) for i in ids if i != "b" and not (i == "c" and "b" not in ids)}

    monkeypatch.setattr(behavior.sandbox, "profile", profile)
    baseline, corpus = behavior.stable_baseline({}, {}, [{"id": i, "call": "m:f"} for i in "abcd"], [{"call": "m:f"}])
    assert set(baseline) == {"a"} and [c["id"] for c in corpus] == ["a", "d"]
    assert runs[-1] == runs[-2] == ["a", "d"]
