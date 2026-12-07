"""How the agent side reaches the sandbox: over HTTP when deployed, in-process for local development."""
import os

import httpx


def environment(spec: dict, version: str) -> dict:
    """Sandbox environment of a project at its "from_version" or "to_version".

    Other packages may need newer releases too, so a project can set "to_environment".
    """
    extra = {**spec.get("environment", {}), **(spec.get("to_environment", {}) if version == "to_version" else {})}
    return {"dependency": spec["dependency"], "version": spec[version], **extra}


def environment_with(spec: dict, name: str, version: str, others: dict[str, str] | None = None) -> dict:
    """The project's current environment with one package, and optionally others, at another version."""
    env = dict(spec.get("environment", {}))
    pins = {p.split("==")[0]: p for p in env.get("extra", [])}
    if spec.get("dependency"):
        pins[spec["dependency"]] = f"{spec['dependency']}=={spec['from_version']}"
    pins |= {n: f"{n}=={v}" for n, v in (others or {}).items()}
    pins.pop(name, None)
    return {**env, "dependency": name, "version": version, "extra": sorted(pins.values())}


def installed(env: dict) -> dict:
    return _call("installed", env)


def _call(name: str, *args):
    if "RUNNER_URL" not in os.environ:
        from runner import sandbox_runner  # not present in the deployed app image
        return getattr(sandbox_runner, name)(*args)
    path = "/tests" if name == "run_tests" else f"/{name}"
    response = httpx.post(os.environ["RUNNER_URL"] + path, json=dict(zip(("env", "files", "calls"), args)),
                          timeout=1000, headers={"Authorization": f"Bearer {os.environ['RUNNER_TOKEN']}"})
    if response.status_code == 422:
        raise RuntimeError(str(response.json()["detail"])[:800])
    response.raise_for_status()
    return response.json()


def record(env: dict, files: dict[str, str]) -> list[dict]:
    return _call("record", env, files)


def profile(env: dict, files: dict[str, str], calls: list[dict]) -> dict:
    return _call("profile", env, files, calls)


def reach(env: dict, files: dict[str, str], calls: list[dict]) -> dict:
    return _call("reach", env, files, calls)


def run_tests(env: dict, files: dict[str, str]) -> dict:
    return _call("run_tests", env, files)
