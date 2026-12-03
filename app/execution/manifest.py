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


def upgrade(files: dict[str, str], dependency: str, version: str) -> dict[str, str]:
    """Manifest files whose limit on the dependency excludes the new major version, with the limit raised."""
    new = {path: _raise_limit(text, dependency, version) for path, text in files.items() if MANIFESTS.search(path)}
    return {path: text for path, text in new.items() if text != files[path]}
