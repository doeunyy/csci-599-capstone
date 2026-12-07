"""Freeze a verified workspace into an immutable patch bound to a repository revision."""
import difflib
import hashlib
import json
import re
from pathlib import Path


def _files(root: Path) -> dict[str, Path]:
    return {str(p.relative_to(root)): p for p in sorted(root.rglob("*"))
            if p.is_file() and "__pycache__" not in p.parts}


def read_files(root: Path) -> dict[str, str]:
    return {rel: path.read_text() for rel, path in _files(root).items()}


def is_test(path: str) -> bool:
    """Test code in any common layout. The agent may not change what it checks."""
    *folders, name = path.split("/")
    return bool({"tests", "test"} & set(folders)) or bool(re.fullmatch(r"(test_.*|.*_test|tests|conftest)\.py", name))


def revision(repo: Path) -> str:
    """Content hash of the whole repository."""
    digest = hashlib.sha256()
    for rel, path in _files(repo).items():
        digest.update(rel.encode() + b"\0" + hashlib.sha256(path.read_bytes()).digest())
    return digest.hexdigest()


def build_patch(repo: Path, workspace: Path, added_tests: dict[str, str] | None = None) -> bytes:
    changed, diff = {}, []
    original = read_files(repo)
    for rel, new in {**read_files(workspace), **(added_tests or {})}.items():
        old = original.get(rel, "")
        if new != old:
            changed[rel] = new
            lines = difflib.unified_diff(old.splitlines(True), new.splitlines(True), f"a/{rel}" if rel in original else "/dev/null", f"b/{rel}")
            diff += [x if x.endswith("\n") else f"{x}\n\\ No newline at end of file\n" for x in lines]
    tests = [rel for rel in changed if is_test(rel) and rel not in (added_tests or {})]
    return json.dumps({"base_revision": revision(repo), "files": changed, "tests": tests, "added_tests": sorted(added_tests or {}), "diff": "".join(diff)}).encode()
