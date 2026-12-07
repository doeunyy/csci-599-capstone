"""Trusted runner: the only component that starts containers.

Untrusted repository code gets no network, no mounts, no secrets, a read-only
image, an unprivileged user, and CPU / memory / PID / time limits.
"""
import hashlib
import json
import re
import subprocess
import time
import uuid
from pathlib import Path

ROOT = Path(__file__).parent
PACKAGE = re.compile(r"[A-Za-z0-9]([\w.-]*[A-Za-z0-9])?")
VERSION = re.compile(r"\d+(\.\d+)*(\.?post\d+)?")
MAX_IMAGES = 60
TIMEOUT_S = 120
MAX_OUTPUT = 20_000_000
last_use: dict[str, float] = {}
# A package name with optional extras and version limits. No URLs, paths, options or shell syntax.
REQUIREMENT = re.compile(r"[A-Za-z0-9][\w.-]*(\[[\w,-]+\])?([<>=!~]=?[\w.*]+(,[<>=!~]=?[\w.*]+)*)?")


def image(env: dict) -> str:
    """Return the image for an environment, building it once. `env` may come from an untrusted repository."""
    dependency, version = env.get("dependency"), env.get("version")  # without them: the project's own environment
    python, as_of = env.get("python", "3.12"), env.get("as_of", "2100-01-01")
    requirements = sorted(env.get("requirements", []))
    if dependency and not (PACKAGE.fullmatch(dependency) and VERSION.fullmatch(version or "")):
        raise ValueError(f"not a released package version: {dependency}=={version}")
    pins = [f"{dependency}=={version}"] if dependency else []
    for pin in env.get("extra", []):  # other packages at an exact version
        name, _, release = pin.partition("==")
        if not (PACKAGE.fullmatch(name) and VERSION.fullmatch(release)):
            raise ValueError(f"not a released package version: {pin}")
        pins.append(pin)
    if not re.fullmatch(r"3\.\d{1,2}", python) or not re.fullmatch(r"\d{4}-\d\d-\d\d", as_of):
        raise ValueError("invalid environment")
    if bad := [r for r in requirements if not REQUIREMENT.fullmatch(r)]:
        raise ValueError(f"requirements not accepted: {bad}")
    args = {"PYTHON": python, "AS_OF": as_of, "REQUIREMENTS": " ".join(requirements), "DEPENDENCY": " ".join(pins) or "pytest"}
    recipe = json.dumps(args).encode() + (ROOT / "harness" / "run.py").read_bytes() + (ROOT / "sandbox.Dockerfile").read_bytes()
    tag = f"tracelock-sandbox:{hashlib.sha256(recipe).hexdigest()[:16]}"
    last_use[tag] = time.time()
    if subprocess.run(["docker", "image", "inspect", tag], capture_output=True).returncode:
        build = subprocess.run(
            ["docker", "build", "-q", "-t", tag, "-f", str(ROOT / "sandbox.Dockerfile"),
             *(part for k, v in args.items() for part in ("--build-arg", f"{k}={v}")), str(ROOT)],
            capture_output=True, text=True, timeout=900)
        if build.returncode:
            raise RuntimeError(f"could not build the environment: {build.stderr[-800:]}")
        _forget_old_images()
    return tag


def _forget_old_images() -> None:
    """Environments can be rebuilt at any time, so only the ones used last are kept. Images in use are skipped by Docker.

    The date of an image says little: one built from the cache keeps its old date and would be removed before its first use.
    """
    listed = subprocess.run(["docker", "images", "tracelock-sandbox", "--format", "{{.Repository}}:{{.Tag}}"], capture_output=True, text=True)
    for tag in sorted(listed.stdout.split(), key=lambda t: -last_use.get(t, 0))[MAX_IMAGES:]:
        subprocess.run(["docker", "rmi", tag], capture_output=True)


def _run(env: dict, task: dict) -> subprocess.CompletedProcess:
    process = _start(env, task)
    if process.returncode == 125 and "No such image" in process.stderr:  # another process removed it in between
        process = _start(env, task)
    return process


def _start(env: dict, task: dict) -> subprocess.CompletedProcess:
    tag, name = image(env), f"tracelock-{uuid.uuid4().hex[:12]}"
    command = [
        "docker", "run", "--rm", "-i", "--name", name, "--pull", "never",
        "--network", "none", "--read-only", "--tmpfs", "/tmp:size=64m,mode=1777", "--tmpfs", "/work:size=64m,mode=1777",
        "--user", "65534:65534", "--cap-drop", "ALL", "--security-opt", "no-new-privileges",
        "--memory", "512m", "--cpus", "1", "--pids-limit", "128",
        "-e", "PYTHONHASHSEED=0",  # sets keep their order between runs
        "-e", "PYTHONDONTWRITEBYTECODE=1", "-e", "PYTHONPATH=/work/src:/work", tag,
    ]
    try:
        return subprocess.run(command, input=json.dumps(task), capture_output=True, text=True, timeout=TIMEOUT_S)
    except subprocess.TimeoutExpired:
        subprocess.run(["docker", "kill", name], capture_output=True)
        return subprocess.CompletedProcess(command, 124, "", f"timed out after {TIMEOUT_S}s")


def _result(process: subprocess.CompletedProcess) -> dict:
    try:
        return json.loads(process.stdout[:MAX_OUTPUT])
    except json.JSONDecodeError:
        return {}


def installed(env: dict) -> dict:
    """Installed packages by normalized name: version and the modules they provide."""
    return _result(_run(env, {"mode": "installed", "files": {}}))


def record(env: dict, files: dict[str, str]) -> list[dict]:
    """Calls the repository's own tests make into its code."""
    calls = _result(_run(env, {"mode": "record", "files": files})).get("calls", [])
    return [{"id": ".".join([c["call"].split(":")[1], *(step[0] for step in c.get("then", [])[-1:])]) + f" #{i}", **c} for i, c in enumerate(calls)]


def profile(env: dict, files: dict[str, str], calls: list[dict]) -> dict:
    """Observed behavior per call; empty if the harness itself failed."""
    return _result(_run(env, {"mode": "profile", "files": files, "calls": calls}))


def reach(env: dict, files: dict[str, str], calls: list[dict]) -> dict:
    """The modules whose code each call runs."""
    return _result(_run(env, {"mode": "reach", "files": files, "calls": calls}))


def run_tests(env: dict, files: dict[str, str], hidden: dict[str, str] | None = None) -> dict:
    """Run the repository's tests, or the evaluator's hidden tests when given.

    `passed` counts tests, so code that exits early with status 0 does not look like success.
    """
    result = _run(env, {"mode": "tests", "files": files, "hidden": hidden})
    output = (result.stdout + result.stderr)[-20_000:]
    counts = {k: int(n) for n, k in re.findall(r"(\d+) (passed|failed|errors?)", output.strip().rsplit("\n", 1)[-1])}
    return {"ok": result.returncode == 0, "passed": counts.get("passed", 0), "output": output}
