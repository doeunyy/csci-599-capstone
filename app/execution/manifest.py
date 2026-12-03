"""Find and raise the version limit of one dependency. Done by code, not by the model."""
import re

MANIFESTS = re.compile(r"(^|/)(pyproject\.toml|setup\.cfg|setup\.py|requirements[\w.-]*\.txt)$")


def _raise_limit(text: str, dependency: str, version: str) -> str:
    major = version.split(".")[0]
    name = re.escape(dependency)
    # pydantic==1.10.27  ->  pydantic==2.14.4
    text = re.sub(rf"(?<![\w.-])({name}(?:\[[\w, -]*\])?)\s*==\s*[\w.]+", rf"\g<1>=={version}", text)
    # "pydantic~=1.0", "pydantic>=1.8,<2"  ->  pydantic>=2.0
    text = re.sub(rf"(?<![\w.-])({name}(?:\[[\w, -]*\])?)\s*(?:[~<>!]=?)[\w.*]+(?:\s*,\s*[~<>=!]=?\s*[\w.*]+)*", rf"\g<1>>={major}.0", text)
    # Poetry: pydantic = "^1.9"
    return re.sub(rf'^({name}\s*=\s*)"[\^~<>=]*[\d][^"]*"', rf'\g<1>">={major}.0"', text, flags=re.M)


def upgrade(files: dict[str, str], dependency: str, version: str) -> dict[str, str]:
    """Manifest files whose limit on the dependency changes."""
    new = {path: _raise_limit(text, dependency, version) for path, text in files.items() if MANIFESTS.search(path)}
    return {path: text for path, text in new.items() if text != files[path]}
