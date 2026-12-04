"""Find and raise the version limit of one dependency. Done by code, not by the model."""
import re

from packaging.specifiers import InvalidSpecifier, SpecifierSet

MANIFESTS = re.compile(r"(^|/)(pyproject\.toml|setup\.cfg|setup\.py|requirements[\w.-]*\.txt)$")


def _excludes(spec: str, version: str) -> bool:
    """True when no release of the new major version satisfies the limit."""
    major = version.split(".")[0]
    named = re.findall(rf"(?<![\d.]){major}(?:\.\d+)*", spec)
    try:
        allowed = SpecifierSet(spec.replace(" ", ""))
    except InvalidSpecifier:
        return False
    return not any(allowed.contains(v) for v in (version, f"{major}.0", f"{major}.999", *named))


def _raise_limit(text: str, dependency: str, version: str) -> str:
    major = version.split(".")[0]
    name = re.escape(dependency)

    def replace(match: re.Match) -> str:
        spec = match[2].strip()
        if not _excludes(spec, version):
            return match[0]
        return match[1] + (f"=={version}" if spec.startswith("==") and "," not in spec else f">={major}.0")

    # pydantic==1.10.27, "pydantic~=1.0", "pydantic[email]>=1.8,<2"
    text = re.sub(rf"(?<![\w.-])({name}(?:\[[\w, -]*\])?)(\s*(?:[~<>!=]=?)\s*[\w.*]+(?:\s*,\s*[~<>=!]=?\s*[\w.*]+)*)", replace, text)
    # Poetry: pydantic = "^1.9"  or  pydantic = {version = "^1.9", extras = [...]}
    def poetry(match: re.Match) -> str:
        old = re.match(r"\D*(\d+)", match[2])
        return match[0] if not old or int(old[1]) >= int(major) else f'{match[1]}">={major}.0"'

    return re.sub(rf'^({name}\s*=\s*(?:\{{.*?version\s*=\s*)?)"([\^~<>=]*\d[^"]*)"', poetry, text, flags=re.M)


def _set_minimum(text: str, dependency: str, version: str, below: str = "") -> str:
    """Require at least the verified version: pins become the new version, other limits a lower bound."""
    limit = f">={version}" + (f",<{below}" if below else "")
    name = re.escape(dependency).replace("\\-", "[-_.]")

    def replace(match: re.Match) -> str:
        spec = match[2].strip()
        return match[1] + (f"=={version}" if spec.startswith("==") and "," not in spec else limit)

    text = re.sub(rf"(?<![\w.-])({name}(?:\[[\w, -]*\])?)(\s*(?:[~<>!=]=?)\s*[\w.*]+(?:\s*,\s*[~<>=!]=?\s*[\w.*]+)*)", replace, text, flags=re.I)
    text = re.sub(rf"^({name})[ \t]*$", rf"\1{limit}", text, flags=re.M | re.I)  # a bare name in requirements.txt
    if "[tool.poetry" not in text:  # there, a bare name in a list is an extra, not a requirement
        text = re.sub(rf"""(["']){name}\1(?=\s*[,\]])""", lambda m: f"{m[1]}{dependency}{limit}{m[1]}", text, flags=re.I)
    return re.sub(rf'^({name}\s*=\s*(?:\{{.*?version\s*=\s*)?)"([\^~<>=]*\d[^"]*|\*)"', rf'\1"{limit}"', text, flags=re.M | re.I)


def apply(files: dict[str, str], spec: dict) -> dict[str, str]:
    """Manifest files that must change for this upgrade."""
    if not spec.get("from_scan"):
        return upgrade(files, spec["dependency"], spec["to_version"])
    new = {path: text for path, text in files.items() if MANIFESTS.search(path)}
    for name, version, below in [(spec["dependency"], spec["to_version"], spec.get("below", "")), *((n, v, "") for n, v in spec.get("together", {}).items())]:
        new = {path: _set_minimum(text, name, version, below) for path, text in new.items()}
    return {path: text for path, text in new.items() if text != files[path]}


def upgrade(files: dict[str, str], dependency: str, version: str) -> dict[str, str]:
    """Manifest files whose limit on the dependency excludes the new major version, with the limit raised."""
    new = {path: _raise_limit(text, dependency, version) for path, text in files.items() if MANIFESTS.search(path)}
    return {path: text for path, text in new.items() if text != files[path]}
