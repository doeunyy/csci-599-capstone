"""What the Python Package Index knows about a package. Only package names are sent."""
import re

import httpx
from packaging.specifiers import InvalidSpecifier, SpecifierSet
from packaging.version import InvalidVersion, Version

INDEX = "https://pypi.org/pypi"


def stable_releases(data: dict, python: str) -> list[str]:
    """Final releases with a wheel that the given Python version accepts, oldest first."""
    found = []
    for text, files in data.get("releases", {}).items():
        try:
            version = Version(text)
        except InvalidVersion:
            continue
        if version.is_prerelease or version.is_devrelease:
            continue
        for f in files:
            try:
                accepts = SpecifierSet(f.get("requires_python") or "").contains(f"{python}.0")
            except InvalidSpecifier:
                accepts = True
            if f["packagetype"] == "bdist_wheel" and not f["yanked"] and accepts:
                found.append(version)
                break
    return [str(v) for v in sorted(found)]


def releases(name: str, python: str) -> list[str]:
    """Usable releases of a package, or an empty list when the index does not know it."""
    if not re.fullmatch(r"[A-Za-z0-9][\w.-]*", name):
        return []
    response = httpx.get(f"{INDEX}/{name}/json", timeout=30, follow_redirects=True)
    if response.status_code == 404:
        return []
    response.raise_for_status()
    return stable_releases(response.json(), python)


def between(versions: list[str], old: str, new: str) -> list[str]:
    """Releases after `old`, up to and including `new`."""
    return [v for v in versions if Version(old) < Version(v) <= Version(new)]
