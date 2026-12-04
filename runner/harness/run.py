"""Runs inside the sandbox container. Reads files and a task from stdin, writes the result to stdout.

tests   runs pytest.
record  runs the repository's tests and captures the calls they make into its own code.
profile repeats recorded calls and describes what each one returned or raised.
"""
import datetime
import functools
import importlib
import inspect
import itertools
import json
import math
import os
import re
import sys
from pathlib import Path

MAX_CALLS, MAX_ITEMS = 400, 2000
task = json.load(sys.stdin)
for root, files in (("/work", task["files"]), ("/tmp/hidden", task.get("hidden") or {})):
    for rel, content in files.items():
        target = Path(root, rel)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content)



def add_package_metadata() -> None:
    """Many packages read their own installed version at import time, but the code here is not installed."""
    try:
        import tomllib
        config = tomllib.loads(task["files"].get("pyproject.toml", ""))
    except Exception:
        return
    name = config.get("project", {}).get("name") or config.get("tool", {}).get("poetry", {}).get("name")
    if name and re.fullmatch(r"[\w.-]+", name):
        folder = Path(f"/work/{re.sub(r'[-.]+', '_', name)}-0.0.0.dist-info")
        folder.mkdir(exist_ok=True)
        (folder / "METADATA").write_text(f"Metadata-Version: 2.1\nName: {name}\nVersion: 0.0.0\n")


add_package_metadata()
PYTEST = ["-q", "--disable-warnings", "--tb=short", "-p", "no:cacheprovider", "-o", "addopts=", "--continue-on-collection-errors"]
if task["mode"] == "tests":
    tests = "/tmp/hidden" if task.get("hidden") else "/work/tests"
    os.execvp(sys.executable, [sys.executable, "-m", "pytest", *PYTEST, tests])

# Keep the result channel separate from anything the app prints.
result_out = os.fdopen(os.dup(1), "w")
os.dup2(2, 1)
SOURCE = Path("/work/src") if Path("/work/src").is_dir() else Path("/work")
sys.path[:0] = [str(SOURCE), "/work"]
MODULES = [".".join(p.relative_to(SOURCE).with_suffix("").parts).removesuffix(".__init__")
           for p in sorted(SOURCE.rglob("*.py")) if p.relative_to(SOURCE).parts[0] not in ("tests", "docs", "setup.py", "conftest.py")]
ROOTS = {m.split(".")[0] for m in MODULES}


def owned(cls) -> bool:
    return cls.__module__.split(".")[0] in ROOTS


def from_numpy(value) -> bool:
    return type(value).__module__ == "numpy" and hasattr(value, "dtype") and hasattr(value, "tolist")


def describe(value, depth=0):
    if isinstance(value, float) and not math.isfinite(value):
        return {"__float__": str(float(value))}  # JSON has no such numbers
    if value is None or type(value) in (bool, int, float, str):
        return value
    if isinstance(value, (list, tuple)):
        return [describe(v, depth + 1) for v in value]
    if type(value) is dict:
        if all(type(k) is str for k in value):
            return {k: describe(v, depth + 1) for k, v in value.items()}
        return {"__pairs__": [[describe(k, depth + 1), describe(v, depth + 1)] for k, v in value.items()]}
    if from_numpy(value):
        if isinstance(value, (float, str)):  # float64 and str_ behave like the built-in types
            return value.item()
        if not value.shape:
            return {"dtype": str(value.dtype), "value": describe(value.item(), depth + 1)}
        return {"dtype": str(value.dtype), "shape": list(value.shape), "values": describe(value.ravel()[:MAX_ITEMS].tolist(), depth + 1)}
    if isinstance(value, (datetime.date, datetime.time)):
        # The same moment can carry different time zone objects, for example timezone.utc and TzInfo(0).
        return {"__type__": type(value).__name__, "value": value.isoformat()}
    if inspect.isgenerator(value):
        return {"__generator__": [describe(v, depth + 1) for v in itertools.islice(value, 100)]}
    if depth > 8 or not owned(type(value)):
        return {"__type__": type(value).__name__, "repr": re.sub(r" at 0x[0-9a-f]+", "", repr(value)[:2000])}
    # An object of the repository's own: its data plus its computed properties.
    try:
        fields = dict(value)
    except Exception:
        fields = {k: v for k, v in getattr(value, "__dict__", {}).items() if not k.startswith("_")}
    found = {"__class__": type(value).__name__, "fields": {str(k): describe(v, depth + 1) for k, v in fields.items()}}
    for cls in type(value).__mro__:
        for name, member in vars(cls).items():
            if owned(cls) and isinstance(member, property) and not name.startswith("_abc") and f".{name}" not in found:
                try:
                    found[f".{name}"] = describe(getattr(value, name), depth + 1)
                except Exception as exc:
                    found[f".{name}"] = {"__raises__": type(exc).__name__}
    return found


def error_details(exc):
    """Structured details that callers can read from an exception, such as validation errors."""
    try:
        return [{"loc": [str(p) for p in e["loc"]], "type": str(e["type"]), "msg": str(e["msg"])} for e in exc.errors()]
    except Exception:
        return None


def encode(value):
    """Arguments that JSON cannot hold but that can be rebuilt exactly."""
    if from_numpy(value) and value.dtype.kind in "biuf" and value.size <= MAX_ITEMS:
        return {"__array__": value.tolist(), "dtype": str(value.dtype)}
    raise TypeError


def decode(value):
    if isinstance(value, dict):
        if value.keys() == {"__array__", "dtype"}:
            import numpy
            return numpy.array(value["__array__"], dtype=value["dtype"])[()]
        if value.keys() == {"__pairs__"}:
            return {k: decode(v) for k, v in value["__pairs__"]}
        return {k: decode(v) for k, v in value.items()}
    return [decode(v) for v in value] if isinstance(value, list) else value


def installed() -> dict:
    from importlib import metadata
    modules = {}
    for module, names in metadata.packages_distributions().items():
        for name in names:
            modules.setdefault(re.sub(r"[-_.]+", "-", name).lower(), []).append(module)
    return {re.sub(r"[-_.]+", "-", d.metadata["Name"]).lower(): {"version": d.version} for d in metadata.distributions()
            if d.metadata["Name"]} | {name: {"version": metadata.version(name), "modules": sorted(m)} for name, m in modules.items()}


def record() -> dict:
    seen, nesting = {}, [0]

    def wrap(function, call, skip):
        @functools.wraps(function)
        def recorder(*args, **kwargs):
            if nesting[0] == 0 and len(seen) < MAX_CALLS:  # only calls made by the tests themselves
                try:
                    key = json.dumps([call, args[skip:], kwargs], sort_keys=True, default=encode, allow_nan=False)
                    seen.setdefault(key, {"call": call, "args": json.loads(key)[1], "kwargs": json.loads(key)[2]})
                except (TypeError, ValueError):
                    pass
            nesting[0] += 1
            try:
                return function(*args, **kwargs)
            finally:
                nesting[0] -= 1
        return recorder

    for module_name in MODULES:
        try:
            module = importlib.import_module(module_name)
        except Exception:
            continue
        for name, member in list(vars(module).items()):
            if name.startswith("_") or getattr(member, "__module__", None) != module_name:
                continue
            try:
                if inspect.isclass(member):
                    if not inspect.isabstract(member):
                        member.__init__ = wrap(member.__init__, f"{module_name}:{name}", 1)
                elif inspect.isfunction(member):
                    setattr(module, name, wrap(member, f"{module_name}:{name}", 0))
            except (AttributeError, TypeError):
                continue
    import pytest
    pytest.main([*PYTEST, "/work/tests"])
    return {"calls": list(seen.values())}


def profile() -> dict:
    observations = {}
    for case in task["calls"]:
        try:
            module, name = case["call"].split(":")
            output = getattr(importlib.import_module(module), name)(*decode(case["args"]), **decode(case.get("kwargs", {})))
            observations[case["id"]] = {"output": describe(output), "exception": None}
        except Exception as exc:
            observations[case["id"]] = {"output": None, "exception": type(exc).__name__, "detail": str(exc)[:400],
                                        "errors": error_details(exc)}
    return observations


json.dump({"record": record, "profile": profile, "installed": installed}[task["mode"]](), result_out)
result_out.flush()
