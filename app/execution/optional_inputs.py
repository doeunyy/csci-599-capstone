"""Fill in what recorded calls leave out: optional fields of records and optional arguments.

Behavior behind an input that nobody recorded would otherwise never be compared. Source is parsed, never executed, here.
"""
import ast

from app.execution.patch import is_test
from app.execution.variants import final_inputs, key, walk, with_inputs

VALUES = ["7", 7, 1.5, "text", True, ["7"], {"a": "7"}]
MAX_CALLS = 160


def _fields(node: ast.ClassDef) -> list[str]:
    """Names under which a record class accepts its annotated fields."""
    found = []
    for item in node.body:
        if isinstance(item, ast.AnnAssign) and isinstance(item.target, ast.Name) and not item.target.id.startswith("_"):
            options = item.value.keywords if isinstance(item.value, ast.Call) else []
            alias = next((k.value.value for k in options if k.arg == "alias" and isinstance(k.value, ast.Constant)), None)
            found.append(alias or item.target.id)
    return found


def _optional_arguments(node: ast.FunctionDef, skip: int) -> list[str]:
    positional = [a.arg for a in node.args.posonlyargs + node.args.args][skip:]
    optional = positional[len(positional) - len(node.args.defaults):] if node.args.defaults else []
    return optional + [a.arg for a, default in zip(node.args.kwonlyargs, node.args.kw_defaults) if default is not None]


def _read(files: dict[str, str]) -> tuple[list[list[str]], dict[str, tuple[list[str], int]]]:
    """(field names per record class, optional arguments and number of positional parameters per call name)"""
    records, calls = [], {}
    for path, text in files.items():
        if not path.endswith(".py") or is_test(path):
            continue
        module = path.removeprefix("src/").removesuffix(".py").replace("/", ".").removesuffix(".__init__")
        for node in ast.parse(text).body:
            if isinstance(node, ast.ClassDef):
                if fields := _fields(node):
                    records.append(fields)
                init = next((n for n in node.body if isinstance(n, ast.FunctionDef) and n.name == "__init__"), None)
                if init:
                    calls[f"{module}:{node.name}"] = [a.arg for a in init.args.args][1:], _optional_arguments(init, 1)
            elif isinstance(node, ast.FunctionDef):
                calls[f"{module}:{node.name}"] = [a.arg for a in node.args.args], _optional_arguments(node, 0)
    return records, calls


def _add(inputs: list, path: tuple, name: str, value) -> list:
    """A copy of the inputs with one more entry in the dictionary at `path`."""
    if not path:
        return {**inputs, name: value}
    copy = dict(inputs) if isinstance(inputs, dict) else list(inputs)
    copy[path[0]] = _add(copy[path[0]], path[1:], name, value)
    return copy


def fill(files: dict[str, str], corpus: list[dict]) -> list[dict]:
    """Recorded calls with one missing optional input added, taking turns between inputs."""
    records, calls = _read(files)
    streams, done = [], set()
    for case in corpus:
        inputs = final_inputs(case)
        missing = []
        for path, node in walk(inputs):
            if isinstance(node, dict) and len(path) >= 2 and all(isinstance(k, str) and not k.startswith("__") for k in node):
                # A record of this class: every key is one of its fields.
                missing += [(path, f) for fields in records if len(node) > 0 and set(node) <= set(fields) for f in fields if f not in node]
        if case["call"] in calls and not case.get("then"):
            positional, optional = calls[case["call"]]
            given = {*positional[:len(inputs[0])], *inputs[1]}
            missing += [((1,), a) for a in optional if a not in given]
        for path, name in missing:
            where = (case["call"], tuple(p for p in path if isinstance(p, str)), name)
            if where not in done:  # one recorded call per optional input is enough
                done.add(where)
                streams.append((case, path, name))
    found, seen = [], set()
    for value in VALUES:
        for case, path, name in streams:
            new = with_inputs(case, _add(inputs=final_inputs(case), path=path, name=name, value=value))
            if key(new) not in seen and len(found) < MAX_CALLS:
                seen.add(key(new))
                found.append({"id": f"{case['id']}: {name} set to {value!r}", **new})
    return found
