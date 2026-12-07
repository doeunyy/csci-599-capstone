"""Check the dependency upgrade of a local Git checkout, for example in a continuous integration job. No model and no server.

Usage: python -m app.check [FOLDER] --base REVISION     versions that changed since a revision, such as the target of a pull request
       python -m app.check [FOLDER] --to numpy==2.4.0   versions you name

Exit status: 0 no behavior change found, or no upgrade to check, 1 the upgrade breaks tests or changes behavior, 2 it could not be checked.
"""
import argparse
import os
import re
import subprocess
import sys
from pathlib import Path

from packaging.version import InvalidVersion, Version

from app.importer import ImportRefused, _text_files, describe, runtime_names
from app.scanner import BREAKS, SILENT, UNKNOWN
from app.upgrade_prs import NotAnUpgrade, comment_text, compare_versions, version_changes


def revision(folder: Path, name: str) -> tuple[dict[str, str], str]:
    """(text files, date) of one revision. Nothing is checked out, so code from a pull request is only read."""
    def git(*args: str) -> bytes:
        return subprocess.run(["git", "-C", str(folder), *args], capture_output=True, check=True).stdout

    commit = git("rev-parse", "--verify", "--end-of-options", f"{name}^{{commit}}").decode().strip()
    return _text_files(git("archive", "--format=tar.gz", "--prefix=repository/", commit)), git("show", "-s", "--format=%cs", commit).decode().strip()


def named(wanted: list[str], files: dict[str, str]) -> dict[str, tuple[str, str]]:
    changes = {}
    for text in wanted:
        match = re.fullmatch(r"([\w.-]+)==([\w.]+)", text)
        name = re.sub(r"[-_.]+", "-", match[1]).lower() if match else ""
        if name not in runtime_names(files):
            raise NotAnUpgrade(f"{text} does not name a version of a package this project uses")
        changes[name] = ("", str(Version(match[2])))
    return changes


def check(folder: Path, base: str, wanted: list[str]) -> dict:
    result = {"upgrades": {}, "outcome": UNKNOWN, "detail": ""}
    try:
        files, when = revision(folder, base or "HEAD")
        try:
            spec, refused = describe(files, when), None
        except ImportRefused as exc:  # matters only if the pull request upgrades something
            spec, refused = {"environment": {"python": "3.12"}}, exc
        result["upgrades"] = changes = named(wanted, files) if wanted else version_changes(files, revision(folder, "HEAD")[0], spec["environment"]["python"])
        if refused:
            raise refused
        spec["source"] = "local"  # its own tests are the source of behavior
        return compare_versions(spec, files, changes, [])[0]
    except subprocess.CalledProcessError as exc:
        return {**result, "detail": exc.stderr.decode(errors="replace").strip()[:300]}
    except NotAnUpgrade as exc:  # most pull requests are not upgrades, and must not fail for it
        return {**result, "detail": str(exc)[:300], "skipped": not wanted}
    except (ImportRefused, InvalidVersion, RuntimeError, KeyError) as exc:
        return {**result, "detail": str(exc)[:300]}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("folder", nargs="?", type=Path, default=Path("."))
    choice = parser.add_mutually_exclusive_group(required=True)
    choice.add_argument("--base", default="")
    choice.add_argument("--to", nargs="+", default=[])
    args = parser.parse_args()
    result = check(args.folder, args.base, args.to)
    text = f"**TraceLock: nothing to check**, because {result['detail']}." if result.get("skipped") else comment_text(result)
    print(text)
    if summary := os.environ.get("GITHUB_STEP_SUMMARY"):  # shown on the page of the GitHub job
        with open(summary, "a") as f:
            f.write(text + "\n")
    if result.get("skipped"):
        return 0
    return 2 if result["outcome"] == UNKNOWN else int(result["outcome"] in (BREAKS, SILENT))


if __name__ == "__main__":
    sys.exit(main())
