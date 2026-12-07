"""Find public functions no recorded input calls, and try to exercise them with recorded values.

Source is parsed, never executed, here. Candidate calls only run inside the sandbox.
"""
import ast
import itertools

from app.execution.patch import is_test

MAX_CALLS_PER_FUNCTION = 12
MAX_CALLS = 150


def public_functions(files: dict[str, str]) -> dict[str, int]:
    """module:function -> number of required positional parameters."""
    found = {}
    for path, content in files.items():
        if not path.endswith(".py") or is_test(path):
            continue
        module = path.removeprefix("src/").removesuffix(".py").replace("/", ".").removesuffix(".__init__")
        for node in ast.parse(content).body:
            if isinstance(node, ast.FunctionDef) and not node.name.startswith("_"):
                required = len(node.args.posonlyargs + node.args.args) - len(node.args.defaults)
                found[f"{module}:{node.name}"] = required
    return found


def uncovered(files: dict[str, str], corpus: list[dict]) -> dict[str, int]:
    called = {c["call"] for c in corpus}
    return {f: n for f, n in public_functions(files).items() if f not in called}


def _leaves(value):
    children = value.values() if isinstance(value, dict) else value if isinstance(value, list) else None
    if children is None:
        yield value
    else:
        for child in children:
            yield from _leaves(child)


def synthesize(files: dict[str, str], corpus: list[dict]) -> list[dict]:
    """Calls to uncovered functions built from whole recorded arguments plus one text and one number."""
    pool = []
    for value in [a for c in corpus for a in (*c["args"], *filter(None, [c.get("kwargs")]))]:
        if value not in pool:
            pool.append(value)
    leaves = [v for value in pool for v in _leaves(value)]
    for kind in (str, int):
        pool += [v for v in leaves if type(v) is kind and v not in pool][:1]
    # The whole arguments first, so that small limits still reach realistic calls.
    pool = pool[:6] + [p for p in pool[6:] if not isinstance(p, (dict, list))]
    calls = [
        {"id": f"auto {name.split(':')[1]} #{i}", "call": name, "args": list(args)}
        for name, count in uncovered(files, corpus).items() if 0 < count <= 3
        for i, args in enumerate(itertools.islice(itertools.product(pool, repeat=count), MAX_CALLS_PER_FUNCTION))
    ]
    return calls[:MAX_CALLS]
