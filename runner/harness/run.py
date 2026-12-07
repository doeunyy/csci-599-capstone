"""Runs inside the sandbox container. Reads files and a task from stdin, writes the result to stdout.

tests   runs pytest.
record  runs the repository's tests and captures the calls they make into its own code.
reach   counts which installed modules recorded calls use.
profile repeats recorded calls, including method calls on the objects they return, and describes what each one returned or raised.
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
import signal
import sys
import time
from pathlib import Path

MAX_CALLS, MAX_ITEMS = 400, 2000
MAX_STEPS, MAX_PER_METHOD = 5, 10
MAX_CALL_S, MAX_TOTAL_S = 3, 100
WORK = os.environ.get("TRACELOCK_WORK", "/work")  # another folder only in unit tests
task = json.load(sys.stdin)
for root, files in ((WORK, task["files"]), ("/tmp/hidden", task.get("hidden") or {})):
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
        folder = Path(f"{WORK}/{re.sub(r'[-.]+', '_', name)}-0.0.0.dist-info")
        folder.mkdir(exist_ok=True)
        (folder / "METADATA").write_text(f"Metadata-Version: 2.1\nName: {name}\nVersion: 0.0.0\n")


add_package_metadata()
PYTEST = ["-q", "--disable-warnings", "--tb=short", "-p", "no:cacheprovider", "-o", "addopts=", "--continue-on-collection-errors"]
TESTS = f"{WORK}/tests" if Path(WORK, "tests").is_dir() else WORK  # otherwise pytest looks everywhere
if task["mode"] == "tests":
    tests = "/tmp/hidden" if task.get("hidden") else TESTS
    os.execvp(sys.executable, [sys.executable, "-m", "pytest", *PYTEST, tests])

# Keep the result channel separate from anything the app prints.
result_out = os.fdopen(os.dup(1), "w")
os.dup2(2, 1)
SOURCE = Path(WORK, "src") if Path(WORK, "src").is_dir() else Path(WORK)
sys.path[:0] = [str(SOURCE), WORK]
MODULES = [".".join(p.relative_to(SOURCE).with_suffix("").parts).removesuffix(".__init__")
           for p in sorted(SOURCE.rglob("*.py")) if p.relative_to(SOURCE).parts[0] not in ("docs", "setup.py", "conftest.py", "noxfile.py")
           and not {"tests", "test"} & set(p.relative_to(SOURCE).parts) and not re.fullmatch(r"(test_.*|.*_test|tests)\.py", p.name)]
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
    if isinstance(value, (set, frozenset)):
        return {"__set__": sorted((describe(v, depth + 1) for v in value), key=lambda v: json.dumps(v, sort_keys=True, default=str))}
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
    seen, methods, objects, nesting = {}, {}, {}, [0]

    def note(call, args, kwargs, then=()):
        key = json.dumps([call, args, kwargs, then], sort_keys=True, default=encode, allow_nan=False)
        _, args, kwargs, then = json.loads(key)
        entry = {"call": call, "args": args, "kwargs": kwargs, **({"then": then} if then else {})}
        seen.setdefault(key, entry)
        return entry

    def note_method(target, name, args, kwargs):
        """A method call is stored with what made the object and the calls before it, so that it can be repeated."""
        _, entry = objects.pop(id(target), (None, None))
        if entry is None or len(entry.get("then", [])) >= MAX_STEPS:
            return
        where = (entry["call"], name)
        if methods.get(where, 0) < MAX_PER_METHOD:
            methods[where] = methods.get(where, 0) + 1
            objects[id(target)] = (target, note(entry["call"], entry["args"], entry["kwargs"], [*entry.get("then", []), [name, args, kwargs]]))

    def wrap(function, call, skip, method=""):
        @functools.wraps(function)
        def recorder(*args, **kwargs):
            entry = None
            if nesting[0] == 0 and len(seen) < MAX_CALLS:  # only calls made by the tests themselves
                try:
                    if method:
                        note_method(args[0], method, args[1:], kwargs)
                    else:
                        entry = note(call, args[skip:], kwargs)
                except (TypeError, ValueError):
                    pass
            nesting[0] += 1
            try:
                result = function(*args, **kwargs)
            finally:
                nesting[0] -= 1
            made = args[0] if function.__name__ == "__init__" else result
            if entry and owned(type(made)):
                objects[id(made)] = (made, entry)  # keeps the object alive, so that its id stays unique
            return result
        return recorder

    modules, replaced = [], {}
    for module_name in MODULES:
        try:
            modules.append(importlib.import_module(module_name))
        except (Exception, SystemExit):
            continue
    for module in modules:
        for name, member in list(vars(module).items()):
            if name.startswith("_") or getattr(member, "__module__", None) != module.__name__:
                continue
            call = f"{module.__name__}:{name}"
            try:
                if inspect.isclass(member):
                    for key, value in list(vars(member).items()):
                        if key.startswith("_") or inspect.iscoroutinefunction(getattr(value, "__func__", value)):
                            continue
                        if inspect.isfunction(value):
                            setattr(member, key, wrap(value, call, 1, method=key))
                        elif isinstance(value, classmethod) and inspect.isfunction(value.__func__):
                            setattr(member, key, classmethod(wrap(value.__func__, f"{call}.{key}", 1)))
                    if not inspect.isabstract(member):
                        member.__init__ = wrap(member.__init__, call, 1)
                elif inspect.isfunction(member):
                    replaced[member] = wrap(member, call, 0)
            except Exception:  # some classes refuse changes
                continue
    for module in modules:  # also where a function was imported by name, for example into the package itself
        for name, member in list(vars(module).items()):
            if inspect.isfunction(member) and member in replaced:
                setattr(module, name, replaced[member])
    import pytest
    pytest.main([*PYTEST, TESTS])
    return {"calls": list(seen.values())}


class Slow(BaseException):
    """Not an Exception, so that the application does not catch it."""


def stop_slow_call(*_):
    raise Slow


def repeat(case):
    """Make a recorded call, then the method calls that followed. Returns what the last one gives."""
    module, names = case["call"].split(":")
    target = importlib.import_module(module)
    for name in names.split("."):
        target = getattr(target, name)
    made = target(*decode(case["args"]), **decode(case.get("kwargs", {})))
    steps = case.get("then", [])
    for i, (name, args, kwargs) in enumerate(steps):
        try:
            result = getattr(made, name)(*decode(args), **decode(kwargs))
        except Exception:
            if i == len(steps) - 1:
                raise
    return made if not steps or result is None else result  # without a result, what the call did to the object counts


def reach() -> dict:
    """Which installed modules each call runs. An upgrade of a module that no call uses was not compared."""
    used, started = {}, time.monotonic()
    signal.signal(signal.SIGALRM, stop_slow_call)
    for case in task["calls"]:
        touched = set()

        def watch(frame, event, arg):
            if event == "call":
                touched.add(frame.f_globals.get("__name__") or "")
            elif event == "c_call":
                touched.add(getattr(arg, "__module__", None) or type(getattr(arg, "__self__", None)).__module__)

        if time.monotonic() - started > MAX_TOTAL_S:
            break
        signal.setitimer(signal.ITIMER_REAL, MAX_CALL_S)
        try:
            for tracer in (None, watch):  # the first time may import modules, which is not use
                sys.setprofile(tracer)
                try:
                    describe(repeat(case))
                except (Exception, SystemExit):
                    pass
        except Slow:
            pass
        finally:
            sys.setprofile(None)
            signal.setitimer(signal.ITIMER_REAL, 0)
        used[case["id"]] = sorted({str(name).split(".")[0] for name in touched})
    return used


def profile() -> dict:
    for module in dict.fromkeys(case["call"].split(":")[0] for case in task["calls"]):
        try:
            importlib.import_module(module)  # importing can take long and is not part of a call
        except (Exception, SystemExit):
            pass
    observations, started = {}, time.monotonic()
    signal.signal(signal.SIGALRM, stop_slow_call)
    for case in task["calls"]:
        begun = time.monotonic()
        if begun - started > MAX_TOTAL_S:
            break
        signal.setitimer(signal.ITIMER_REAL, MAX_CALL_S)
        try:
            seen = {"output": describe(repeat(case)), "exception": None}
        except Slow:
            continue
        except (Exception, SystemExit) as exc:
            seen = {"output": None, "exception": type(exc).__name__, "detail": str(exc)[:400], "errors": error_details(exc)}
        finally:
            signal.setitimer(signal.ITIMER_REAL, 0)
        now = time.monotonic()
        # Calls near a limit are left out of the original behavior, or a slower moment would look like a difference.
        observations[case["id"]] = seen | ({"slow": True} if now - begun > MAX_CALL_S / 3 or now - started > MAX_TOTAL_S / 2 else {})
    return observations


json.dump({"record": record, "profile": profile, "reach": reach, "installed": installed}[task["mode"]](), result_out)
result_out.flush()
