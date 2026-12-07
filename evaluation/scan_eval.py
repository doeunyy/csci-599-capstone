"""How often does an upgrade change behavior although all tests pass? Follows evaluation/SCAN.md. No model is involved.

Usage: uv run python -m evaluation.scan_eval select repos      (round 1. Needs the GitHub CLI, signed in)
       uv run python -m evaluation.scan_eval select packages   (round 2)
       uv run python -m evaluation.scan_eval scan packages     (writes evaluation/results/scan-packages)
       uv run python -m evaluation.scan_eval plan packages     (plans all upgrades found by the final scan)
"""
import hashlib
import json
import re
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from app import importer
from app.execution import sandbox_client as sandbox
from app.execution.patch import is_test, read_files
from app.packages import between, releases
from app.scanner import Original, Scanner
from app.upgrade_plan import make_plan, works
from evaluation.real_repos import LICENSES, Rejected, counts, gh
from runner import sandbox_runner

ROOT = Path(__file__).parent
CACHE = ROOT.parent / "data-real" / "scan"
PROJECTS = CACHE / "projects"
TOP_PACKAGES = "https://hugovk.github.io/top-pypi-packages/top-pypi-packages.min.json"
STARS = ["30..60", "61..150", "151..500", "501..3000"]
WANTED, WORKERS = {"repos": 12, "packages": 25}, 8
MIN_USES = 5
sandbox_runner.MAX_IMAGES = 1000  # several scans share the machine


def repositories(page: int) -> list[str]:
    saved = CACHE / f"repositories-{page}.json"  # search once; GitHub limits it strictly
    if saved.exists():
        return json.loads(saved.read_text())
    found = set()
    for license_key in sorted(LICENSES):
        for stars in STARS:
            query = f"language:python license:{license_key} stars:{stars} pushed:2023-07-01..2025-06-30 size:<20000"
            items = gh("-X", "GET", "search/repositories", "-f", f"q={query}", "-f", "per_page=100", "-f", f"page={page}")["items"]
            found |= {item["full_name"] for item in items if not item["fork"]}
            time.sleep(6)
    ordered = sorted(found, key=lambda name: hashlib.sha256(name.encode()).hexdigest())
    CACHE.mkdir(parents=True, exist_ok=True)
    saved.write_text(json.dumps(ordered))
    return ordered


def _published(name: str) -> str | None:
    """GitHub repository of a package that meets the conditions on its metadata."""
    try:
        data = importer.httpx.get(f"https://pypi.org/pypi/{name}/json", timeout=30).json()
    except Exception:
        return None
    info, latest = data.get("info", {}), max((f["upload_time"][:7] for f in data.get("urls", [])), default="")
    needs = [r for r in info.get("requires_dist") or [] if "extra" not in r]
    if not "2023-07" <= latest <= "2025-06" or not needs:
        return None
    addresses = [info.get("home_page") or "", *(info.get("project_urls") or {}).values()]
    found = [m for a in addresses if (m := re.match(r"https?://github\.com/([\w-]+/[\w.-]+)", a)) and "sponsors" not in a]
    return found[0][1].removesuffix(".git").rstrip(".") if found else None


def packages(page: int) -> list[str]:
    """Repositories behind 1,000 of the most installed packages per page, in hash order."""
    saved = CACHE / f"packages-{page}.json"
    if saved.exists():
        return json.loads(saved.read_text())
    names = sorted((r["project"] for r in importer.httpx.get(TOP_PACKAGES, timeout=60, follow_redirects=True).json()["rows"]), key=lambda n: hashlib.sha256(n.encode()).hexdigest())
    with ThreadPoolExecutor(20) as workers:
        found = list(dict.fromkeys(r for r in workers.map(_published, names[(page - 1) * 1000:page * 1000]) if r))
    CACHE.mkdir(parents=True, exist_ok=True)
    saved.write_text(json.dumps(found))
    return found


def _download(owner: str, repo: str, ref: str) -> tuple[bytes, str, str]:
    """The importer's download, with the commit looked up by the signed-in GitHub CLI."""
    commit = gh(f"repos/{owner}/{repo}/commits/{ref}")
    data = importer.httpx.get(f"https://codeload.github.com/{owner}/{repo}/tar.gz/{commit['sha']}", timeout=120).content
    if len(data) > importer.MAX_DOWNLOAD:
        raise Rejected("too large")
    return data, commit["sha"], commit["commit"]["committer"]["date"][:10]


def current(spec: dict) -> dict:
    return {**spec["environment"], **({"dependency": spec["dependency"], "version": spec["from_version"]} if spec.get("dependency") else {})}


def examine(repo: str, frame: str) -> dict:
    """Check the conditions. The project stays on disk for the scan."""
    existing = list(PROJECTS.glob(repo.replace("/", "-").lower() + "-???????"))
    name = existing[0].name if existing else importer.import_repository(f"https://github.com/{repo}", "", PROJECTS)
    spec, files = json.loads((PROJECTS / name / "fixture.json").read_text()), read_files(PROJECTS / name / "repo")
    if sum(len(t) for p, t in files.items() if p.startswith(tuple(spec["editable"])) and p.endswith(".py") and not is_test(p)) > 150_000:
        raise Rejected("application too large")
    if len(importer.runtime_names(files)) < (2 if frame == "repos" else 1):
        raise Rejected("too few runtime dependencies")
    env = current(spec)
    passed, failed = counts(sandbox.run_tests(env, files))
    if passed < 10 or failed > 0.1 * (passed + failed):
        raise Rejected(f"{passed} tests pass, {failed} fail")
    calls = len(sandbox.record(env, files))
    if calls < 10:
        raise Rejected(f"only {calls} calls can be recorded")
    original = Original(spec, files, [])
    newer = {n: original.uses(n) for n in importer.runtime_names(files)
             if n in original.packages and between(releases(n, env["python"]), original.packages[n]["version"], "99999")}
    if len(newer) < 2 if frame == "repos" else max(newer.values(), default=0) < MIN_USES:
        raise Rejected(f"newer dependencies and compared calls that use them: {newer}")
    return {"repository": repo, "project": name, "source": spec["source"], "as_of": env["as_of"], "tests": passed, "calls": calls, "dependencies": newer}


def attempt(repo: str, frame: str) -> tuple[str, dict | None, str]:
    try:
        return repo, examine(repo, frame), "accepted"
    except Exception as exc:
        return repo, None, f"{'' if isinstance(exc, (Rejected, importer.ImportRefused)) else type(exc).__name__ + ': '}{exc}".replace("\n", " ")[:160]


def select(frame: str) -> None:
    """Continues where an earlier selection stopped. The next page of search results is used when one is exhausted."""
    importer._download = _download
    PROJECTS.mkdir(parents=True, exist_ok=True)
    saved = ROOT / f"scan_{frame}.json"
    state = json.loads(saved.read_text()) if saved.exists() else {"selected": [], "examined": []}
    found, log = state["selected"], state["examined"]
    known = {e["repository"] for e in log}
    for page in range(1, 16):
        pool = [r for r in (repositories if frame == "repos" else packages)(page) if r not in known]
        print("page", page, len(pool), "candidates", flush=True)
        for start in range(0, len(pool), WORKERS):
            if len(found) >= WANTED[frame]:
                return
            with ThreadPoolExecutor(WORKERS) as workers:
                for repo, spec, reason in workers.map(lambda r: attempt(r, frame), pool[start:start + WORKERS]):
                    if len(found) < WANTED[frame]:
                        found += [spec] if spec else []
                        log.append({"repository": repo, "result": reason})
                        print(f"{repo:50} {reason}", flush=True)
            saved.write_text(json.dumps({"selected": found, "examined": log}, indent=1) + "\n")


def scan(frame: str) -> None:
    out = ROOT / "results" / f"scan-{frame}"
    out.mkdir(parents=True, exist_ok=True)

    def one(spec: dict) -> None:
        target = out / f"{spec['project']}.json"
        if target.exists():
            return
        started, scanner = time.time(), Scanner(CACHE / f"{frame}-{spec['project']}.db", PROJECTS)
        scanner.scan(spec["project"])
        status = scanner.watch(spec["project"])["status"]
        target.write_text(json.dumps({**spec, "status": status, "seconds": round(time.time() - started), "upgrades": scanner.results(spec["project"])}, indent=1) + "\n")
        print(spec["project"], status, [(u["dependency"], u["outcome"]) for u in scanner.results(spec["project"])], flush=True)

    with ThreadPoolExecutor(WORKERS) as workers:
        list(workers.map(one, json.loads((ROOT / f"scan_{frame}.json").read_text())["selected"]))


def plan(frame: str) -> None:
    """In how many steps can a project take all its upgrades?"""
    out = ROOT / "results" / f"plan-{frame}"
    out.mkdir(parents=True, exist_ok=True)

    def one(source: Path) -> None:
        found = json.loads(source.read_text())
        if len(found["upgrades"]) < 2 or (out / source.name).exists():
            return
        started, root, trials = time.time(), PROJECTS / found["project"], []
        original = Original(json.loads((root / "fixture.json").read_text()), read_files(root / "repo"), json.loads((root / "corpus.json").read_text()))
        steps, left_out = make_plan(found["upgrades"], lambda packages: trials.append(len(packages)) or works(original, packages))
        (out / source.name).write_text(json.dumps({"project": found["project"], "upgrades": len(found["upgrades"]), "steps": steps, "left_out": left_out,
                                                   "trials": len(trials), "seconds": round(time.time() - started)}, indent=1) + "\n")
        print(found["project"], len(found["upgrades"]), [len(s["packages"]) for s in steps], left_out, flush=True)

    with ThreadPoolExecutor(4) as workers:
        for done in [workers.submit(one, p) for p in sorted((ROOT / "results" / f"scan-{frame}-final").glob("*.json"))]:
            try:
                done.result()
            except Exception as exc:
                print("FAILED", type(exc).__name__, str(exc)[:200], flush=True)


if __name__ == "__main__":
    {"select": select, "scan": scan, "plan": plan}[sys.argv[1]](sys.argv[2])
