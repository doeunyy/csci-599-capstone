import json
import subprocess
import sys
from pathlib import Path

import pytest

from app.recorder import Mask
from app.recordings import RecordingRefused, accept

FILES = {"shop/__init__.py": "", "shop/service.py": "from shop.util import tax\nclass Order:\n    def __init__(self, n): self.n = n\n"
         "def create(order, email): return tax(order['total'])\n", "shop/util.py": "def tax(x): return x * 2\n"}
APPLICATION = """
import sys
sys.path[:0] = [{root!r}, {recorder!r}]
import recorder
recorder.start("shop", "calls.jsonl")
from shop.service import Order, create
assert create({{"total": 5, "customer_name": "Ada Lovelace", "note": "call +1 213 555 0199"}}, "ada@example.com") == 10
create({{"total": 5, "customer_name": "Ada Lovelace", "note": "call +1 213 555 0199"}}, "ada@example.com")
Order(3); create({{"total": object()}}, email="x@y.z") if False else None
"""


def test_a_running_application_is_recorded_without_personal_data(tmp_path):
    for path, text in FILES.items():
        (tmp_path / path).parent.mkdir(exist_ok=True)
        (tmp_path / path).write_text(text)
    code = APPLICATION.format(root=str(tmp_path), recorder=str(Path("app").resolve()))
    subprocess.run([sys.executable, "-c", code], cwd=tmp_path, check=True)
    text = (tmp_path / "calls.jsonl").read_text()
    calls = [json.loads(line) for line in text.splitlines()]
    assert [c["call"] for c in calls] == ["shop.service:create", "shop.service:Order"]  # inner calls and repetitions are left out
    assert calls[0]["args"][0]["total"] == 5
    for private in ("Ada", "Lovelace", "ada@", "example.com", "213 555"):
        assert private not in text
    accepted, report = accept(text.encode(), FILES, [])
    assert report["added"] == 2 and accepted[0]["id"].startswith("live create")


def test_masks_keep_the_shape_and_equality():
    mask = Mask()
    one = mask.clean("jo.smith@mail.com")
    assert one == mask.clean("jo.smith@mail.com") and one != "jo.smith@mail.com" and one.index("@") == 8
    assert mask.clean({"created": "2026-01-02T03:04:05", "qty": 12, "sku": "AB-12"}) == {"created": "2026-01-02T03:04:05", "qty": 12, "sku": "AB-12"}
    assert mask.clean(5551234, "phone") != 5551234 and mask.clean(True, "phone") is True


def test_uploaded_recordings_are_checked():
    lines = [{"call": "shop.service:create", "args": [1, "a@b.co"]}, {"call": "os:system", "args": ["id"]}, {"call": "shop.service:create", "args": 3}]
    raw = "\n".join(map(json.dumps, lines)) + "\nnot json\n"
    calls, report = accept(raw.encode(), FILES, [])
    assert report == {"added": 1, "unknown_function": 1, "malformed": 2, "duplicate": 0} and "a@b.co" not in json.dumps(calls)
    with pytest.raises(RecordingRefused):
        accept(b"x" * 3_000_001, FILES, [])
