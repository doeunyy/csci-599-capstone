"""The runner keeps the environments it needs. Docker is replaced by a small stand-in."""
import subprocess

import pytest

from runner import sandbox_runner


@pytest.fixture
def docker(monkeypatch):
    images = [f"tracelock-sandbox:old{i}" for i in range(sandbox_runner.MAX_IMAGES)]

    def run(command, **_):
        done = lambda code=0, out="", err="": subprocess.CompletedProcess(command, code, out, err)  # noqa: E731
        match command[1]:
            case "image":
                return done(int(command[3] not in images))
            case "build":
                images.append(command[command.index("-t") + 1])  # built from the cache, so its date makes it the oldest
            case "images":
                return done(out="\n".join(images))
            case "rmi":
                images.remove(command[2])
            case "run":
                if not docker.ready:
                    docker.ready = True
                    images.remove(command[-1])
                return done(0 if command[-1] in images else 125, "{}", "" if command[-1] in images else "No such image")
        return done()

    docker = type("Docker", (), {"images": images, "ready": True})()
    monkeypatch.setattr(sandbox_runner.subprocess, "run", run)
    monkeypatch.setattr(sandbox_runner, "last_use", {})
    return docker


ENV = {"dependency": "numpy", "version": "2.0"}


def test_a_new_environment_replaces_an_unused_one(docker):
    tag = sandbox_runner.image(ENV)
    assert tag in docker.images and len(docker.images) == sandbox_runner.MAX_IMAGES


def test_an_environment_removed_by_another_process_is_built_again(docker):
    docker.ready = False
    assert sandbox_runner._run(ENV, {}).returncode == 0
