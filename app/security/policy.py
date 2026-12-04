"""Code-enforced limits on what the agent may read and what a proposed patch may contain."""
import ast
from pathlib import Path, PurePosixPath

from app.execution.patch import is_test
from app.security.assertions import unsafe_test_change

MAX_FILES = 40
MAX_BYTES = 200_000
READABLE = {".py", ".md", ".txt", ".toml", ".cfg", ".ini", ".json", ".yaml", ".yml"}
# A patch may import these, the dependency, and whatever the repository already imports. A migration
# needs no new way to reach the network, the filesystem or other processes, so none can be introduced.
SAFE_IMPORTS = {
    "__future__", "abc", "annotated_types", "collections", "contextlib", "copy", "dataclasses", "datetime", "decimal",
    "enum", "fractions", "functools", "itertools", "json", "math", "numbers", "operator", "pydantic_core", "re",
    "string", "types", "typing", "typing_extensions", "uuid", "warnings",
}
DANGEROUS_NAMES = {"eval", "exec", "compile", "open", "__import__", "__builtins__", "globals", "breakpoint", "input"}
# Parts of the dependency itself that reach files or native code.
DANGEROUS_PARTS = {"numpy": {
    "load", "loads", "save", "savez", "savez_compressed", "fromfile", "tofile", "memmap", "loadtxt", "savetxt", "genfromtxt", "fromregex",
    "DataSource", "ctypeslib", "f2py", "distutils", "npyio", "open_memmap", "dump", "testing"}}


class PolicyViolation(Exception):
    pass


def check_read(path: str, workspace: Path) -> Path:
    """Return the file to read, or raise PolicyViolation."""
    pure = PurePosixPath(path)
    target = workspace / pure
    if pure.is_absolute() or ".." in pure.parts or not target.resolve().is_relative_to(workspace.resolve()):
        raise PolicyViolation(f"{path}: outside the repository workspace")
    if pure.suffix not in READABLE or not target.is_file():
        raise PolicyViolation(f"{path}: no such readable file")
    return target


def _parts(tree: ast.AST) -> set[str]:
    """Attribute names and names imported from modules."""
    found = {n.attr for n in ast.walk(tree) if isinstance(n, ast.Attribute)}
    for node in ast.walk(tree):
        if isinstance(node, ast.Import | ast.ImportFrom):
            found |= {part for a in node.names for part in a.name.split(".")} | set((getattr(node, "module", "") or "").split("."))
    return found


def _root(node: ast.AST) -> str:
    while isinstance(node, ast.Attribute | ast.Subscript | ast.Call):
        node = node.func if isinstance(node, ast.Call) else node.value
    return node.id if isinstance(node, ast.Name) else ""


def _replaced_parts(tree: ast.AST, own: set[str]) -> set[str]:
    """Other packages' objects that the code changes at run time, such as `httpx.Client.__init__ = ...`."""
    foreign = {(a.asname or a.name).split(".")[0] for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names if a.name.split(".")[0] not in own}
    foreign |= {a.asname or a.name for n in ast.walk(tree) if isinstance(n, ast.ImportFrom) and not n.level
                and (n.module or "").split(".")[0] not in own for a in n.names}
    found = set()
    for node in ast.walk(tree):
        targets = node.targets if isinstance(node, ast.Assign) else [node.target] if isinstance(node, ast.AugAssign | ast.AnnAssign) else []
        found |= {_root(t) for t in targets if isinstance(t, ast.Attribute)}
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in ("setattr", "delattr") and node.args:
            found.add(_root(node.args[0]))
    return found & foreign


def _imports_and_names(tree: ast.AST) -> tuple[set[str], set[str]]:
    imports, names = set(), set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imports |= {a.name for a in node.names}
        elif isinstance(node, ast.ImportFrom) and node.module and not node.level:
            imports |= {node.module, *(f"{node.module}.{a.name}" for a in node.names)}
        elif isinstance(node, ast.Name):
            names.add(node.id)
    return imports, names


def _check_code(path: str, content: str, dependency: str, sources: dict[str, str]) -> None:
    try:
        imports, names = _imports_and_names(ast.parse(content))
    except SyntaxError as exc:
        raise PolicyViolation(f"{path}: not valid Python ({exc.msg}, line {exc.lineno})") from exc
    if any(n == f"{dependency}.v1" or n.startswith(f"{dependency}.v1.") for n in imports):
        raise PolicyViolation(f"{path}: importing {dependency}.v1 is not a migration")
    known = [_imports_and_names(ast.parse(text)) for text in sources.values()]
    allowed = SAFE_IMPORTS | {dependency} | {m.split(".")[0] for used, _ in known for m in used}
    if new := {m.split(".")[0] for m in imports} - allowed:
        raise PolicyViolation(f"{path}: patch may not introduce imports of {sorted(new)}")
    if new := (names & DANGEROUS_NAMES) - {n for _, used in known for n in used}:
        raise PolicyViolation(f"{path}: patch may not introduce use of {sorted(new)}")
    own = {p.split("/")[1 if p.startswith("src/") else 0] for p in (path, *sources)}
    if new := _replaced_parts(ast.parse(content), own) - {r for text in sources.values() for r in _replaced_parts(ast.parse(text), own)}:
        raise PolicyViolation(f"{path}: patch may not change other packages at run time: {sorted(new)}")
    if new := (_parts(ast.parse(content)) & DANGEROUS_PARTS.get(dependency, set())) - {p for t in sources.values() for p in _parts(ast.parse(t))}:
        raise PolicyViolation(f"{path}: patch may not introduce use of {dependency} {sorted(new)}")


def check_edits(edits: dict[str, str], workspace: Path, editable: list[str], dependency: str,
                sources: dict[str, str], tests: dict[str, str] | None = None) -> None:
    """Raise PolicyViolation unless every edit is an allowed change.

    `tests` holds the original test files while the agent may adapt them. What they check cannot change.
    """
    if not edits:
        raise PolicyViolation("no edits proposed")
    if len(edits) > MAX_FILES or sum(len(c.encode()) for c in edits.values()) > MAX_BYTES:
        raise PolicyViolation("patch exceeds size limit")
    for path, content in edits.items():
        pure = PurePosixPath(path)
        if pure.is_absolute() or ".." in pure.parts or pure.suffix != ".py":
            raise PolicyViolation(f"{path}: path not allowed")
        original = (tests or {}).get(path)
        if original is None and is_test(path):
            raise PolicyViolation(f"{path}: tests are protected")
        if original is None and not any(pure.is_relative_to(prefix) for prefix in editable):
            raise PolicyViolation(f"{path}: outside editable paths {editable}")
        if not (workspace / pure).resolve().is_relative_to(workspace.resolve()):
            raise PolicyViolation(f"{path}: escapes the workspace")
        _check_code(path, content, dependency, sources if original is None else {**sources, path: original})
        if original is not None and (reason := unsafe_test_change(original, content, dependency)):
            raise PolicyViolation(f"{path}: {reason}")
