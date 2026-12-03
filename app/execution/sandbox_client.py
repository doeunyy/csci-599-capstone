"""How the agent side reaches the sandbox: over HTTP when deployed, in-process for local development."""
import os

import httpx


def _call(path: str, body: dict) -> dict:
    response = httpx.post(os.environ["RUNNER_URL"] + path, json=body, timeout=120,
                          headers={"Authorization": f"Bearer {os.environ['RUNNER_TOKEN']}"})
    response.raise_for_status()
    return response.json()


def profile(dependency: str, version: str, files: dict[str, str], corpus: list[dict]) -> dict:
    if "RUNNER_URL" in os.environ:
        return _call("/profile", {"dependency": dependency, "version": version, "files": files, "corpus": corpus})
    from runner import sandbox_runner
    return sandbox_runner.profile(dependency, version, files, corpus)


def run_tests(dependency: str, version: str, files: dict[str, str]) -> dict:
    if "RUNNER_URL" in os.environ:
        return _call("/tests", {"dependency": dependency, "version": version, "files": files})
    from runner import sandbox_runner
    return sandbox_runner.run_tests(dependency, version, files)
