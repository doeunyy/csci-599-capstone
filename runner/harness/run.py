"""Runs inside the sandbox container. Reads files and a task from stdin, writes observations to stdout."""
import importlib
import json
import os
import sys
from pathlib import Path

task = json.load(sys.stdin)
for root, files in (("/work", task["files"]), ("/tmp/hidden", task.get("hidden") or {})):
    for rel, content in files.items():
        target = Path(root, rel)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content)

if task["corpus"] is None:
    tests = "/tmp/hidden" if task.get("hidden") else "/work/tests"
    os.execvp(sys.executable, [sys.executable, "-m", "pytest", "-q", "--disable-warnings", "--tb=short",
                               "-p", "no:cacheprovider", tests])

# Keep the result channel separate from anything the app prints.
result_out = os.fdopen(os.dup(1), "w")
os.dup2(2, 1)
sys.path.insert(0, "/work")


def encode(value):
    if value is None or type(value) in (bool, int, float, str):
        return value
    if type(value) is list:
        return [encode(v) for v in value]
    if type(value) is dict and all(type(k) is str for k in value):
        return {k: encode(v) for k, v in value.items()}
    return {"__type__": type(value).__name__, "repr": repr(value)}


def decode(value):
    if isinstance(value, dict):
        if value.keys() == {"__pairs__"}:
            return {k: decode(v) for k, v in value["__pairs__"]}
        return {k: decode(v) for k, v in value.items()}
    return [decode(v) for v in value] if isinstance(value, list) else value


def error_details(exc):
    """Structured details that callers can read from an exception, such as validation errors."""
    try:
        return [{"loc": [str(p) for p in e["loc"]], "type": str(e["type"]), "msg": str(e["msg"])} for e in exc.errors()]
    except Exception:
        return None


observations = {}
for case in task["corpus"]:
    try:
        module, func = case["call"].split(":")
        output = getattr(importlib.import_module(module), func)(*decode(case["args"]))
        observations[case["id"]] = {"output": encode(output), "exception": None}
    except Exception as exc:
        observations[case["id"]] = {"output": None, "exception": type(exc).__name__, "detail": str(exc)[:400],
                                    "errors": error_details(exc)}
json.dump(observations, result_out)
result_out.flush()
