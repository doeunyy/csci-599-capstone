"""Import a public GitHub repository as a project. Keeps text files only and never runs them here."""
import ast
import io
import json
import re
import shutil
import tarfile
import tomllib
from pathlib import Path, PurePosixPath

import httpx
from packaging.requirements import InvalidRequirement, Requirement

from app.execution.manifest import upgrade

URL = re.compile(r"https://github\.com/([\w-]+)/([\w.-]+?)(?:\.git)?/?")
REF = re.compile(r"[\w./-]{1,100}")
MAX_DOWNLOAD, MAX_FILE, MAX_TOTAL = 30_000_000, 500_000, 6_000_000
NOT_CODE = {"tests", "test", "docs", "examples", "scripts", "benchmarks"}
UPGRADES = {"pydantic": ("1.10.27", "2.14.4"), "numpy": ("1.26.4", "2.4.0")}


class ImportRefused(Exception):
    pass


def _download(owner: str, repo: str, ref: str) -> tuple[bytes, str, str]:
    with httpx.Client(timeout=60, follow_redirects=False) as web:
        commit = web.get(f"https://api.github.com/repos/{owner}/{repo}/commits/{ref}")
        if commit.status_code != 200:
            raise ImportRefused(f"GitHub has no public repository or revision {owner}/{repo} at {ref}")
        sha, when = commit.json()["sha"], commit.json()["commit"]["committer"]["date"][:10]
        data = bytearray()
        with web.stream("GET", f"https://codeload.github.com/{owner}/{repo}/tar.gz/{sha}") as response:
            response.raise_for_status()
            for chunk in response.iter_bytes():
                data += chunk
                if len(data) > MAX_DOWNLOAD:
                    raise ImportRefused("the repository is too large")
    return bytes(data), sha, when


def _text_files(archive: bytes) -> dict[str, str]:
    files, total = {}, 0
    with tarfile.open(fileobj=io.BytesIO(archive), mode="r:gz") as tar:
        for member in tar:
            path = PurePosixPath(*PurePosixPath(member.name).parts[1:])
            if not member.isfile() or member.size > MAX_FILE or ".." in path.parts or path.is_absolute():
                continue
            try:
                files[str(path)] = tar.extractfile(member).read().decode()
            except UnicodeDecodeError:
                continue
            total += member.size
            if total > MAX_TOTAL:
                raise ImportRefused("the repository has too much text")
    return files


def _declared(files: dict[str, str], runtime_only: bool = False) -> list[str]:
    """Requirement strings from pyproject.toml, setup.py and requirements files."""
    found = []
    project = tomllib.loads(files.get("pyproject.toml", ""))
    found += project.get("project", {}).get("dependencies", [])
    flit = project.get("tool", {}).get("flit", {}).get("metadata", {})
    found += flit.get("requires", [])
    poetry = project.get("tool", {}).get("poetry", {})
    groups = [poetry.get("dependencies", {})]
    if not runtime_only:
        extras = {**project.get("project", {}).get("optional-dependencies", {}), **project.get("dependency-groups", {})}
        found += [r for name, group in extras.items() if "test" in name or name == "dev" for r in group if isinstance(r, str)]
        found += flit.get("requires-extra", {}).get("test", [])
        groups += [poetry.get("dev-dependencies", {}), *(g.get("dependencies", {}) for g in poetry.get("group", {}).values())]
    found += [name for group in groups for name in group if name != "python"]  # Poetry limits use another syntax; the date decides
    if "setup.py" in files:
        wanted = ("install_requires",) if runtime_only else ("install_requires", "tests_require", "extras_require")
        for node in ast.walk(ast.parse(files["setup.py"])):
            if isinstance(node, ast.keyword) and node.arg in wanted:
                found += [c.value for c in ast.walk(node.value) if isinstance(c, ast.Constant) and isinstance(c.value, str)]
    for path, text in files.items():
        if re.fullmatch(r"requirements\.txt" if runtime_only else r"requirements[\w.-]*\.txt", path):
            found += [line.split("#")[0].strip() for line in text.splitlines() if line.strip() and line[0] not in "#-"]
    return found


def runtime_names(files: dict[str, str]) -> list[str]:
    """Normalized names of the packages the application itself needs."""
    names = set()
    for text in _declared(files, runtime_only=True):
        try:
            names.add(re.sub(r"[-_.]+", "-", Requirement(text).name).lower())
        except InvalidRequirement:
            continue
    return sorted(names - {"pytest", "python"})


def requirements(files: dict[str, str], dependency: str = "pydantic") -> list[str]:
    kept = {}
    for text in _declared(files):
        try:
            req = Requirement(text)
        except InvalidRequirement:
            continue
        name = req.name.lower()
        if req.url or name in (dependency, "pytest", "python") or (req.marker and not req.marker.evaluate({"extra": ""})):
            continue
        extras = f"[{','.join(sorted(req.extras))}]" if req.extras else ""
        kept.setdefault(name, f"{name}{extras}{req.specifier}")
    return sorted(kept.values())


def import_repository(url: str, ref: str, projects: Path) -> str:
    """Create a project directory and return its name."""
    match = URL.fullmatch(url.strip())
    ref = ref.strip() or "HEAD"
    if not match or not REF.fullmatch(ref) or ".." in ref:
        raise ImportRefused("enter a GitHub address like https://github.com/owner/repository")
    archive, sha, when = _download(*match.groups(), ref)
    files = _text_files(archive)
    packages = sorted({str(PurePosixPath(p).parent) + "/" for p in files
                       if re.fullmatch(r"(src/)?[\w-]+/__init__\.py", p) and PurePosixPath(p).parent.name not in NOT_CODE})
    if not packages or not any(p.startswith("tests/") for p in files):
        raise ImportRefused("need a Python package and a tests folder at the top of the repository")
    dependency = next((d for d, (_, new) in UPGRADES.items() if upgrade(files, d, new)), None)
    name = f"{match[1]}-{match[2]}-{sha[:7]}".lower()
    target = projects / name
    if target.exists():
        raise ImportRefused("this revision was already imported")
    try:
        for rel, text in files.items():
            (target / "repo" / rel).parent.mkdir(parents=True, exist_ok=True)
            (target / "repo" / rel).write_text(text)
        known = {"dependency": dependency, "from_version": UPGRADES[dependency][0], "to_version": UPGRADES[dependency][1]} if dependency else {}
        (target / "fixture.json").write_text(json.dumps({
            "name": name, **known, "editable": packages, "source": f"https://github.com/{match[1]}/{match[2]}/tree/{sha}",
            "environment": {"python": "3.11" if when < "2024" else "3.12", "as_of": when, "requirements": requirements(files, dependency or "")},
        }, indent=2))
        (target / "corpus.json").write_text("[]")  # behavior is recorded from the repository's own tests
    except Exception:
        shutil.rmtree(target, ignore_errors=True)
        raise
    return name
