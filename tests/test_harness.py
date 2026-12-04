"""What runs inside the sandbox: recording the calls that tests make, and repeating them."""
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

HARNESS = Path(__file__).parent.parent / "runner" / "harness" / "run.py"
FILES = {
    "shop/__init__.py": "from shop.prices import total\n",
    "shop/prices.py": "def total(items):\n    return sum(items)\n\ndef stuck():\n    while True: pass\n\ndef tags():\n    return {'b', 'a', 'c'}\n\ndef leave():\n    raise SystemExit(1)\n",
    "shop/cart.py": """
class Cart:
    def __init__(self, owner):
        self.owner, self.items = owner, []
    @classmethod
    def for_guest(cls):
        return cls("guest")
    def add(self, price):
        if price < 0:
            raise ValueError("negative")
        self.items.append(price)
    def total(self):
        return sum(self.items)
""",
    "tests/test_shop.py": """
import shop
from shop.cart import Cart
def test_total():
    assert shop.total([1, 2]) == 3
def test_cart():
    cart = Cart("ann")
    cart.add(5)
    assert cart.total() == 5
    assert Cart.for_guest().total() == 0
""",
}


@pytest.fixture
def harness(tmp_path):
    def run(mode, **task):
        done = subprocess.run([sys.executable, str(HARNESS)], input=json.dumps({"mode": mode, "files": FILES, **task}), capture_output=True, text=True,
                              timeout=60, env={**os.environ, "TRACELOCK_WORK": str(tmp_path), "PYTHONPATH": str(tmp_path)})
        return json.loads(done.stdout)
    return run


def test_functions_imported_by_name_and_methods_are_recorded(harness):
    calls = harness("record")["calls"]
    assert {"call": "shop.prices:total", "args": [[1, 2]], "kwargs": {}} in calls  # the test called shop.total
    assert {"call": "shop.cart:Cart", "args": ["ann"], "kwargs": {}, "then": [["add", [5], {}], ["total", [], {}]]} in calls
    assert {"call": "shop.cart:Cart.for_guest", "args": [], "kwargs": {}, "then": [["total", [], {}]]} in calls


def test_method_calls_are_repeated_on_the_same_object(harness):
    cart = {"call": "shop.cart:Cart", "args": ["ann"]}
    seen = harness("profile", calls=[
        {"id": "total", **cart, "then": [["add", [5], {}], ["total", [], {}]]},
        {"id": "state", **cart, "then": [["add", [5], {}]]},
        {"id": "error", **cart, "then": [["add", [-1], {}]]},
        {"id": "after an error", **cart, "then": [["add", [-1], {}], ["total", [], {}]]}])
    assert seen["total"]["output"] == 5 and seen["after an error"]["output"] == 0
    assert seen["state"]["output"]["fields"] == {"owner": "ann", "items": [5]}  # add() returns nothing, so its effect counts
    assert seen["error"]["exception"] == "ValueError"


def test_one_bad_call_does_not_stop_the_others(harness):
    seen = harness("profile", calls=[{"id": n, "call": f"shop.prices:{n}", "args": a} for n, a in (("stuck", []), ("leave", []), ("total", [[4]]))])
    assert "stuck" not in seen and seen["leave"]["exception"] == "SystemExit" and seen["total"]["output"] == 4


def test_packages_that_a_call_uses_are_counted(harness):
    used = harness("reach", calls=[{"id": "a", "call": "shop.prices:total", "args": [[1]]}, {"id": "b", "call": "shop.cart:Cart", "args": ["x"]}])
    assert "shop" in used["a"] and "shop" in used["b"] and "pytest" not in used["a"]


def test_sets_have_one_description(harness):
    assert harness("profile", calls=[{"id": "t", "call": "shop.prices:tags", "args": []}])["t"]["output"] == {"__set__": ["a", "b", "c"]}
