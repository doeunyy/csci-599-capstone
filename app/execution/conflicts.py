"""Find releases of other packages with which an upgrade works.

An upgrade brings packages along that the project does not name itself. When one of them does not fit, no change to the
project's code can help, but another release of that package often does.
"""
import re

from app.execution import sandbox_client as sandbox
from app.packages import releases

MAX_TRIALS = 24


def alternatives(versions: list[str], current: str) -> list[str]:
    """The newest release first, because a fix may be out already. Then older ones in growing steps."""
    at = versions.index(current)
    newer = versions[-1:] if at < len(versions) - 1 else []
    return newer + [versions[at - step] for step in (1, 2, 4, 8) if at - step >= 0]


def find(before: dict, after: dict, files: dict[str, str], fixed: set[str], wanted: int, hint: str = "") -> dict[str, tuple[str, str]]:
    """Package -> (release that works, limit for the project's requirements). Empty when nothing makes more tests pass.

    Only packages that the upgrade brought along are tried, the ones that `hint` mentions first. `fixed` ones stay.
    """
    old, new = sandbox.installed(before), sandbox.installed(after)
    brought = [n for n, p in new.items() if n not in fixed and p["version"] != old.get(n, {}).get("version")]
    named = set(re.findall(r"[a-z0-9_-]+", hint.lower()))
    brought.sort(key=lambda n: not named & {n, *(m.lower() for m in new[n].get("modules", []))})
    pins, trials = {}, 0

    def passing(name: str = "", version: str = "") -> int:
        nonlocal trials
        trials += 1
        chosen = {**{n: v for n, (v, _) in pins.items()}, **({name: version} if name else {})}
        try:
            return sandbox.run_tests({**after, "extra": [*after.get("extra", []), *(f"{n}=={v}" for n, v in chosen.items())]}, files)["passed"]
        except RuntimeError:  # these versions cannot be installed together
            return -1

    best = passing()
    for name in brought:
        versions, current = releases(name, after.get("python", "3.12")), new[name]["version"]
        if current not in versions:
            continue
        for version in alternatives(versions, current):
            if best >= wanted or trials >= MAX_TRIALS:
                return pins
            if (found := passing(name, version)) <= best:
                continue
            works, broken = versions.index(version), versions.index(current)
            while broken - works > 1 and trials < MAX_TRIALS:  # the newest release before the one that does not fit
                middle = (works + broken) // 2
                works, broken = (middle, broken) if passing(name, versions[middle]) >= found else (works, middle)
            pins[name] = (versions[works], f"!={current}" if works > broken else f"<{versions[broken]}")
            best = found
            break
    return pins
