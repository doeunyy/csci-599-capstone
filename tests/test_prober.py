"""The agent writes inputs, not code, and only calls that work and use a package are kept."""
import pytest

from app.agent import prober
from app.agent.prober import Call, Calls, Step, write_calls

FILES = {"shop/a.py": "import yaml\ndef load(text): ...\ndef other(x): ...\nclass Menu: ...", "tests/test_a.py": "import requests"}


@pytest.fixture
def agent(monkeypatch):
    answers, prompts = [], []
    monkeypatch.setattr(prober.llm, "generate", lambda system, prompt, schema: prompts.append(prompt) or (Calls(calls=answers.pop(0)), {}))
    monkeypatch.setattr(prober.sandbox, "profile", lambda env, files, calls: {
        c["id"]: {"output": 1, "exception": "ValueError" if c["args"] == ["bad"] else None, "detail": "no"} for c in calls})
    monkeypatch.setattr(prober.sandbox, "reach", lambda env, files, calls: {c["id"]: ["yaml"] if "load" in c["call"] else [] for c in calls})
    return answers, prompts


def call(name, args="[]", steps=()):
    return Call(call=name, args_json=args, kwargs_json="{}", steps=list(steps))


def test_failed_calls_are_reported_back_and_corrected(agent):
    answers, prompts = agent
    answers += [[call("shop.a:load", '["bad"]'), call("shop.a:other", "[1]")], [call("shop.a:load", '["a: 1"]')], []]
    kept, rounds = write_calls({}, FILES, {"pyyaml": ["yaml"], "requests": ["requests"]}, [])
    assert [(c["call"], c["args"]) for c in kept] == [("shop.a:load", ["a: 1"])]
    assert "ValueError: no" in prompts[1] and "runs none of the unused packages" in prompts[1]
    assert "requests" not in rounds[0]["uses"]  # only a test imports it


@pytest.mark.parametrize("proposed", [
    call("os:system", '["ls"]'), call("shop.a:__import__"), call("shop.a:load", "{}"), call("shop.a:load", "not json"),
    call("shop.a:Menu", steps=[Step(method="__class__", args_json="[]", kwargs_json="{}")])])
def test_only_the_projects_own_public_code_can_be_called(agent, proposed):
    agent[0].extend([[proposed], []])
    assert write_calls({}, FILES, {"pyyaml": ["yaml"]}, [])[0] == []
