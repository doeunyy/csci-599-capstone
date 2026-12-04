"""Accept recorded calls from a running application. The file is untrusted input and may still contain private data."""
import ast
import json
import re

from app.execution.patch import is_test
from app.recorder import Mask

MAX_BYTES, MAX_CALLS, MAX_ARGUMENTS = 3_000_000, 400, 20_000
CALL = re.compile(r"[A-Za-z_][\w.]*:[A-Za-z_]\w*")


class RecordingRefused(Exception):
    pass


def known_calls(files: dict[str, str]) -> set[str]:
    found = set()
    for path, text in files.items():
        if path.endswith(".py") and not is_test(path):
            module = path.removeprefix("src/").removesuffix(".py").replace("/", ".").removesuffix(".__init__")
            found |= {f"{module}:{n.name}" for n in ast.parse(text).body if isinstance(n, ast.FunctionDef | ast.ClassDef)}
    return found


def accept(raw: bytes, files: dict[str, str], existing: list[dict]) -> tuple[list[dict], dict]:
    """(all calls of the project, what happened to the uploaded ones)"""
    if len(raw) > MAX_BYTES:
        raise RecordingRefused("the recording is larger than 3 MB")
    calls, known, mask = list(existing), known_calls(files), Mask()
    seen = {json.dumps([c["call"], c["args"], c.get("kwargs") or {}], sort_keys=True) for c in existing}
    report = {"added": 0, "unknown_function": 0, "malformed": 0, "duplicate": 0}
    for line in raw.decode("utf-8", "replace").splitlines():
        if not line.strip():
            continue
        try:
            call = json.loads(line)
            name, args, kwargs = call["call"], call["args"], call.get("kwargs", {})
            valid = isinstance(name, str) and CALL.fullmatch(name) and isinstance(args, list) and isinstance(kwargs, dict) and len(line) <= MAX_ARGUMENTS
        except (ValueError, KeyError, TypeError, RecursionError):
            valid = False
        if not valid:
            report["malformed"] += 1
            continue
        if name not in known:
            report["unknown_function"] += 1
            continue
        clean = {"call": name, "args": mask.clean(args), "kwargs": mask.clean(kwargs)}
        key = json.dumps([name, clean["args"], clean["kwargs"]], sort_keys=True)
        if key in seen or len(calls) >= MAX_CALLS:
            report["duplicate"] += 1
            continue
        seen.add(key)
        calls.append({"id": f"live {name.split(':')[1]} #{len(calls)}", **clean})
        report["added"] += 1
    return calls, report
