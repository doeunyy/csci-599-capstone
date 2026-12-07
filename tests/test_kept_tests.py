"""Generated tests are real Python: they are run here against small modules that stand in for the repository."""
import ast
import datetime
import re
import sys
import types

import pytest

from app.execution import kept_tests

SPEC = {"dependency": "numpy", "from_version": "1", "to_version": "2"}
CORPUS = [{"id": "a", "call": "shop:total", "args": [2]}, {"id": "b", "call": "shop:label", "args": [2]},
          {"id": "c", "call": "shop:Cart", "args": [3], "then": [["size", [], {}]]}, {"id": "d", "call": "shop:day", "args": []}]
BASELINE = {"a": {"output": {"sum": 2.0}, "exception": None}, "b": {"output": "x", "exception": None},
            "c": {"output": 3, "exception": None}, "d": {"output": {"day": {"__type__": "date", "value": "2026-01-01"}, "tags": {"__set__": ["a"]}}, "exception": None}}


class Cart:
    def __init__(self, n):
        self.n = n

    def size(self):
        return self.n


def run(env, files):
    """Runs the generated file like pytest would: `files["app.py"]` names the functions that behave wrongly."""
    source = next(text for path, text in files.items() if path.startswith("tests/test_kept"))
    wrong = files["app.py"].split()
    cart = type("Cart", (Cart,), {"size": lambda self: str(self.n)}) if "Cart" in wrong else Cart
    sys.modules["shop"] = types.SimpleNamespace(total=lambda n: {"sum": n if "total" in wrong else float(n)},
                                                label=lambda n: "y" if "label" in wrong else "x", Cart=cart,
                                                day=lambda: {"day": datetime.date(2026, 1, 1), "tags": {"a", "b"} if "day" in wrong else {"a"}})
    scope, failed = {}, []
    exec(source, scope)
    names = [n for n in scope if n.startswith("test_")]
    for name in names:
        try:
            scope[name]()
        except AssertionError:
            failed.append(name)
    return {"ok": not failed, "passed": len(names) - len(failed), "output": "".join(f"FAILED t.py::{n} - x\n" for n in failed)}


@pytest.fixture
def write(monkeypatch):
    monkeypatch.setattr(kept_tests.sandbox, "environment", lambda spec, version: version)
    monkeypatch.setattr(kept_tests.sandbox, "run_tests", run)
    yield lambda upgraded, patched="": kept_tests.write(
        SPEC, *({"app.py": text, "tests/test_old.py": ""} for text in ("", upgraded, patched)), {"changed": ["a", "b", "c", "d"]}, CORPUS, BASELINE)
    sys.modules.pop("shop", None)


def names(files):
    return re.findall(r"def test_(\w+)_\d", "".join(files.values()))


def test_only_tests_that_the_bare_upgrade_fails_are_kept(write):
    assert list(write("total Cart")) == ["tests/test_kept_numpy_2.py"]
    assert names(write("total Cart")) == ["total", "cart_size"]  # 2 is not 2.0
    assert names(write("day")) == ["day"]
    assert write("") == {}


def test_tests_that_fail_with_the_patch_are_dropped(write):
    assert names(write("total Cart", patched="total")) == ["cart_size"]  # for example a change the reviewer accepted


def test_recorded_values_become_python():
    assert kept_tests.literal({"__array__": [1, 2], "dtype": "uint8"}) == "numpy.array([1, 2], dtype='uint8')[()]"
    assert kept_tests.literal({"__pairs__": [[1, "a"]]}) == "{1: 'a'}"
    assert kept_tests.literal({"__class__": "Order", "fields": {"id": 1}}) == "{'id': 1}"
    with pytest.raises(kept_tests.NotLiteral):
        kept_tests.literal([{"__type__": "Lock", "repr": "<lock>"}])


@pytest.mark.parametrize("case", [
    {"call": "shop:f", "args": [], "kwargs": {"a=1); import os; os.system('x'); f(b": 1}},
    {"call": "shop:f(), __import__('os').system('x')", "args": []},
    {"call": "shop:f", "args": [], "then": [["a(); import os; b", [], {}]]},
])
def test_recorded_names_cannot_add_code(case):
    with pytest.raises(kept_tests.NotLiteral):
        kept_tests._test(1, case, 1)


def test_recorded_values_stay_data():
    source = kept_tests._test(1, {"call": "shop:f", "args": ["'); import os #", {"a": '"""'}]}, {"dtype": "int8", "shape": "(1); import os", "values": [1]})
    body = ast.parse(source).body[0].body
    assert len(body) == 2 and not any(isinstance(n, ast.Import) for n in ast.walk(ast.parse(source)))
