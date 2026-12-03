"""Trusted runner: the only component that starts containers.

Untrusted repository code gets no network, no mounts, no secrets, a read-only
image, an unprivileged user, and CPU / memory / PID / time limits.
"""
import json
import re
import subprocess
import uuid

ALLOWED = {("pydantic", "1.10.27"), ("pydantic", "2.14.4")}
TIMEOUT_S = 60
MAX_OUTPUT = 20_000_000


def _run(dependency: str, version: str, task: dict) -> subprocess.CompletedProcess:
    if (dependency, version) not in ALLOWED:
        raise ValueError(f"dependency not allowlisted: {dependency}=={version}")
    name = f"tracelock-{uuid.uuid4().hex[:12]}"
    command = [
        "docker", "run", "--rm", "-i", "--name", name, "--pull", "never",
        "--network", "none", "--read-only", "--tmpfs", "/tmp:size=64m,mode=1777", "--tmpfs", "/work:size=64m,mode=1777",
        "--user", "65534:65534", "--cap-drop", "ALL", "--security-opt", "no-new-privileges",
        "--memory", "512m", "--cpus", "1", "--pids-limit", "128",
        "-e", "PYTHONDONTWRITEBYTECODE=1", "-e", "PYTHONPATH=/work", f"tracelock-sandbox:{dependency}-{version}",
    ]
    try:
        return subprocess.run(command, input=json.dumps(task), capture_output=True, text=True, timeout=TIMEOUT_S)
    except subprocess.TimeoutExpired:
        subprocess.run(["docker", "kill", name], capture_output=True)
        return subprocess.CompletedProcess(command, 124, "", f"timed out after {TIMEOUT_S}s")


def profile(dependency: str, version: str, files: dict[str, str], corpus: list[dict]) -> dict:
    """Observed behavior per input; empty if the harness itself failed."""
    result = _run(dependency, version, {"files": files, "corpus": corpus})
    try:
        return json.loads(result.stdout[:MAX_OUTPUT])
    except json.JSONDecodeError:
        return {}


def run_tests(dependency: str, version: str, files: dict[str, str], hidden: dict[str, str] | None = None) -> dict:
    """Run the repository's tests, or the evaluator's hidden tests when given.

    `passed` counts tests, so code that exits early with status 0 does not look like success.
    """
    result = _run(dependency, version, {"files": files, "corpus": None, "hidden": hidden})
    output = (result.stdout + result.stderr)[-20_000:]
    counts = {k: int(n) for n, k in re.findall(r"(\d+) (passed|failed|errors?)", output.strip().rsplit("\n", 1)[-1])}
    return {"ok": result.returncode == 0, "passed": counts.get("passed", 0), "output": output}
