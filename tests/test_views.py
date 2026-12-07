import subprocess

from app.execution.patch import build_patch
from app.views import brief, patch_files, progress


def test_the_downloaded_patch_applies(tmp_path):
    import json
    old, new = tmp_path / "old", tmp_path / "new"
    for root, files in ((old, {"a.py": "x = 1", "b.py": "b\n"}), (new, {"a.py": "x = 2", "b.py": "b\n", "c.py": "new\n"})):
        root.mkdir()
        for name, text in files.items():
            (root / name).write_text(text)
    diff = json.loads(build_patch(old, new))["diff"]
    assert [(f["path"], f["added"], f["removed"]) for f in patch_files(diff)] == [("a.py", 1, 1), ("c.py", 1, 0)]
    subprocess.run(["git", "init", "-q"], cwd=old, check=True)
    subprocess.run(["git", "apply", "-"], cwd=old, input=diff, text=True, check=True)
    assert (old / "a.py").read_text() == "x = 2" and (old / "c.py").read_text() == "new\n"


def test_progress_has_a_row_for_every_step():
    check = {"event": "verify", "tests_passed": True, "passed": False}
    rows = progress([{**check, "attempt": 0, "drift": [1, 2]}, {"event": "policy_rejected", "attempt": 1, "reason": "no"},
                     {**check, "attempt": 2, "drift": [1]}, {"event": "reviewed", "instruction": "", "accepted": [1], "kept": []},
                     {**check, "attempt": 2, "drift": []}])
    assert [r["label"] for r in rows] == ["Version raised, code unchanged", "Attempt 1", "Attempt 2", "Sent back by you",
                                          "Checked again after your decision"]
    assert [r["width"] for r in rows] == [100, 0, 50, 0, 0]


def test_values_are_shown_briefly():
    assert brief({"output": 3, "exception": None}) == "3"
    assert brief({"output": None, "exception": "KeyError", "detail": "a"}) == "KeyError: a"
    assert brief({"dtype": "uint8", "value": 44}) == "44 (uint8)" and len(brief("x" * 500)) == 161
